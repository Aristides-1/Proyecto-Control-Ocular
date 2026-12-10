package com.eyemotion.apk

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.SystemClock
import android.util.Log
import android.util.Size
import android.widget.Button
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.content.ContextCompat
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarkerResult
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class MinigamesActivity : AppCompatActivity() {

    private lateinit var gameView: MinigameView
    private lateinit var statusText: TextView
    private lateinit var backButton: Button

    private val cameraExecutor: ExecutorService = Executors.newSingleThreadExecutor()
    private var faceHelper: FaceLandmarkerHelper? = null
    private var cameraProvider: ProcessCameraProvider? = null
    private var cameraStarted = false
    private var cameraStarting = false
    private val estimator = GazeEstimator()
    private val calibration = Calibration()

    private val requestPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) startCamera()
            else statusText.text = getString(R.string.permission_needed)
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_minigames)
        gameView = findViewById(R.id.minigameView)
        statusText = findViewById(R.id.minigameStatus)
        backButton = findViewById(R.id.minigameBack)

        calibration.load(this)
        gameView.calibrated = calibration.fitted
        backButton.setOnClickListener {
            if (gameView.currentGame() != null) {
                gameView.backToMenu()
            } else {
                finish()
            }
        }
        statusText.text = if (calibration.fitted) {
            "Mira un juego durante 1.5 s"
        } else {
            "Calibra en Eye Motion para mejorar la precisión"
        }

        faceHelper = FaceLandmarkerHelper(this) { result -> onFaceResult(result) }
        ensureCameraPermission()
    }

    private fun ensureCameraPermission() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
            == PackageManager.PERMISSION_GRANTED
        ) {
            startCamera()
        } else {
            requestPermission.launch(Manifest.permission.CAMERA)
        }
    }

    private fun startCamera() {
        if (cameraStarted || cameraStarting) return
        cameraStarting = true
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener({
            try {
                cameraProvider = future.get()
                val resolutionSelector = ResolutionSelector.Builder()
                    .setResolutionStrategy(
                        ResolutionStrategy(
                            Size(640, 480),
                            ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER
                        )
                    )
                    .build()
                val analysis = ImageAnalysis.Builder()
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                    .setResolutionSelector(resolutionSelector)
                    .build()
                analysis.setAnalyzer(cameraExecutor) { imageProxy ->
                    val helper = faceHelper
                    if (helper != null) helper.detect(imageProxy) else imageProxy.close()
                }
                cameraProvider?.unbindAll()
                cameraProvider?.bindToLifecycle(
                    this,
                    CameraSelector.DEFAULT_FRONT_CAMERA,
                    analysis
                )
                cameraStarting = false
                cameraStarted = true
            } catch (t: Throwable) {
                cameraStarting = false
                Log.e(TAG, "Minigames camera failed", t)
                statusText.text = "Camera error: ${t.message}"
            }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun onFaceResult(result: FaceLandmarkerResult) {
        val now = SystemClock.uptimeMillis()
        val sample = estimator.estimate(result)
        if (!sample.facePresent) {
            runOnUiThread { gameView.onGaze(null, null, now) }
            return
        }
        val mapped = calibration.map(sample.rawX, sample.rawY)
        runOnUiThread {
            gameView.onGaze(mapped.first, mapped.second, now)
            val game = gameView.currentGame()
            statusText.text = when {
                game == null -> "Mira un juego durante 1.5 s"
                game.finished -> game.summary()
                else -> "${game.title} · ${game.summary()}"
            }
        }
    }

    override fun onResume() {
        super.onResume()
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
            == PackageManager.PERMISSION_GRANTED
        ) {
            startCamera()
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        cameraProvider?.unbindAll()
        cameraStarted = false
        cameraStarting = false
        faceHelper?.close()
        faceHelper = null
        cameraExecutor.shutdown()
    }

    companion object {
        private const val TAG = "MinigamesActivity"
    }
}
