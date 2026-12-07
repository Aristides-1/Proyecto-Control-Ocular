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
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

class FaceLandmarkerHelper(
    context: Context,
    private val onResult: (FaceLandmarkerResult) -> Unit
) {
    private val executor = Executors.newSingleThreadExecutor()
    private val watchdog: ScheduledExecutorService = Executors.newSingleThreadScheduledExecutor()
    private val busy = AtomicBoolean(false)
    private val requestSeq = AtomicLong(0)
    private val activeToken = AtomicLong(0)
    private var lastTimestamp = 0L
    private var dispatched = 0L
    private var results = 0L
    private var lastFaces = -1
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
                activeToken.set(0)
                busy.set(false)
                val faces = result.faceLandmarks().size
                results++
                if (faces != lastFaces || results % LOG_EVERY == 0L) {
                    Log.d(TAG, "result #$results: faces=$faces")
                    lastFaces = faces
                }
                onResult(result)
            }
            .setErrorListener { error ->
                activeToken.set(0)
                busy.set(false)
                Log.e(TAG, "FaceLandmarker error", error)
            }
            .build()
        landmarker = FaceLandmarker.createFromOptions(context, options)
    }

    fun detect(imageProxy: ImageProxy) {
        if (!busy.compareAndSet(false, true)) {
            imageProxy.close()
            return
        }
        val token = requestSeq.incrementAndGet()
        activeToken.set(token)
        watchdog.schedule({
            if (activeToken.get() == token && busy.compareAndSet(true, false)) {
                Log.w(TAG, "Watchdog released stalled frame #$token after ${WATCHDOG_MS}ms")
            }
        }, WATCHDOG_MS, TimeUnit.MILLISECONDS)
        executor.execute {
            try {
                val bitmap = imageProxy.toBitmap()
                val rotation = imageProxy.imageInfo.rotationDegrees
                val transformed = transform(bitmap, rotation)
                dispatched++
                if (dispatched % LOG_EVERY == 0L) {
                    Log.d(
                        TAG,
                        "frame #$dispatched: rotation=$rotation src=${bitmap.width}x${bitmap.height} " +
                            "mp=${transformed.width}x${transformed.height}"
                    )
                }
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

    private fun transform(bitmap: Bitmap, rotationDegrees: Int): Bitmap {
        if (rotationDegrees == 0) return bitmap
        val matrix = Matrix()
        matrix.postRotate(rotationDegrees.toFloat())
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
    }

    fun close() {
        executor.shutdown()
        watchdog.shutdownNow()
        landmarker.close()
    }

    companion object {
        private const val TAG = "FaceLandmarkerHelper"
        private const val MODEL_ASSET = "face_landmarker.task"
        private const val LOG_EVERY = 30L
        private const val WATCHDOG_MS = 2500L
    }
}
