package com.eyemotion.apk

import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarkerResult
import kotlin.math.abs

data class GazeSample(
    val rawX: Float,
    val rawY: Float,
    val facePresent: Boolean
)

class GazeEstimator(private val smoothing: Int = 5) {

    private val historyX = ArrayDeque<Float>()
    private val historyY = ArrayDeque<Float>()

    @Volatile
    var lastSample: GazeSample? = null
        private set

    fun reset() {
        synchronized(historyX) {
            historyX.clear()
            historyY.clear()
        }
        lastSample = null
    }

    fun estimate(result: FaceLandmarkerResult): GazeSample {
        val landmarks = result.faceLandmarks().firstOrNull()
        if (landmarks == null || landmarks.size <= CHIN) {
            val missing = GazeSample(0f, 0f, false)
            lastSample = missing
            synchronized(historyX) {
                historyX.clear()
                historyY.clear()
            }
            return missing
        }

        val nose = landmarks[NOSE]
        val left = landmarks[LEFT_CHEEK]
        val right = landmarks[RIGHT_CHEEK]
        val top = landmarks[FOREHEAD]
        val bottom = landmarks[CHIN]

        val faceW = abs(right.x() - left.x()).coerceAtLeast(1e-6f)
        val faceH = abs(bottom.y() - top.y()).coerceAtLeast(1e-6f)
        val centerX = (left.x() + right.x()) / 2f
        val centerY = (top.y() + bottom.y()) / 2f

        val dx = (nose.x() - centerX) / faceW
        val dy = (nose.y() - centerY) / faceH

        val meanX: Float
        val meanY: Float
        synchronized(historyX) {
            historyX.addLast(dx)
            historyY.addLast(dy)
            while (historyX.size > smoothing) historyX.removeFirst()
            while (historyY.size > smoothing) historyY.removeFirst()
            meanX = historyX.sum() / historyX.size
            meanY = historyY.sum() / historyY.size
        }

        val sample = GazeSample(meanX, meanY, true)
        lastSample = sample
        return sample
    }

    companion object {
        const val NOSE = 1
        const val LEFT_CHEEK = 234
        const val RIGHT_CHEEK = 454
        const val FOREHEAD = 10
        const val CHIN = 152
    }
}
