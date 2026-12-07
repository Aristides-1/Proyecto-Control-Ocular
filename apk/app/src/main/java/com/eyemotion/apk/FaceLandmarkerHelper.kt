package com.eyemotion.apk

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Matrix
import android.os.SystemClock
import android.util.Log
import androidx.camera.core.ImageProxy
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.core.Delegate
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarker
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarkerResult
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

class FaceLandmarkerHelper(
    context: Context,
    private val onResult: (FaceLandmarkerResult) -> Unit
) {
    private val executor = Executors.newSingleThreadExecutor()
    private val busy = AtomicBoolean(false)
    private var lastTimestamp = 0L
    private val landmarker: FaceLandmarker

    init {
        val baseOptions = BaseOptions.builder()
            .setModelAssetPath(MODEL_ASSET)
            .setDelegate(Delegate.CPU)
            .build()
        val options = FaceLandmarker.FaceLandmarkerOptions.builder()
            .setBaseOptions(baseOptions)
            .setRunningMode(RunningMode.LIVE_STREAM)
            .setNumFaces(1)
            .setMinFaceDetectionConfidence(0.5f)
            .setMinFacePresenceConfidence(0.5f)
            .setMinTrackingConfidence(0.5f)
            .setOutputFaceBlendshapes(false)
            .setResultListener { result, _ ->
                busy.set(false)
                onResult(result)
            }
            .setErrorListener { error ->
                busy.set(false)
                Log.e(TAG, "FaceLandmarker error", error)
            }
            .build()
        landmarker = FaceLandmarker.createFromOptions(context, options)
    }

    fun detect(imageProxy: ImageProxy, mirror: Boolean) {
        if (!busy.compareAndSet(false, true)) {
            imageProxy.close()
            return
        }
        executor.execute {
            try {
                val bitmap = imageProxy.toBitmap()
                val rotation = imageProxy.imageInfo.rotationDegrees
                val transformed = transform(bitmap, rotation, mirror)
                val mpImage = BitmapImageBuilder(transformed).build()
                val now = SystemClock.uptimeMillis()
                lastTimestamp = if (now <= lastTimestamp) lastTimestamp + 1 else now
                landmarker.detectAsync(mpImage, lastTimestamp)
            } catch (t: Throwable) {
                busy.set(false)
                Log.e(TAG, "Frame processing failed", t)
            } finally {
                imageProxy.close()
            }
        }
    }

    private fun transform(bitmap: Bitmap, rotationDegrees: Int, mirror: Boolean): Bitmap {
        if (!mirror && rotationDegrees == 0) return bitmap
        val matrix = Matrix()
        if (mirror) matrix.postScale(-1f, 1f)
        if (rotationDegrees != 0) matrix.postRotate(rotationDegrees.toFloat())
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
    }

    fun close() {
        executor.shutdown()
        landmarker.close()
    }

    companion object {
        private const val TAG = "FaceLandmarkerHelper"
        private const val MODEL_ASSET = "face_landmarker.task"
    }
}
