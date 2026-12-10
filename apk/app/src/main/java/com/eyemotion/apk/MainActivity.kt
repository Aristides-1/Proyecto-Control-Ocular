package com.eyemotion.apk

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.SystemClock
import android.util.Log
import android.util.Size
import android.widget.Button
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarkerResult
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {

    private lateinit var previewView: PreviewView
    private lateinit var overlay: GazeOverlayView
    private lateinit var statusText: TextView
    private lateinit var detailText: TextView
    private lateinit var actionButton: Button
    private lateinit var layoutButton: Button
    private lateinit var minigamesButton: Button
    private lateinit var gamefaceButton: Button
    private lateinit var zonesSwitch: Switch

    private val cameraExecutor: ExecutorService = Executors.newSingleThreadExecutor()
    private var faceHelper: FaceLandmarkerHelper? = null
    private var cameraProvider: ProcessCameraProvider? = null
    private var cameraStarted = false
    private var cameraStarting = false

    private val estimator = GazeEstimator()
    private val calibration = Calibration()
    private val gazeZones = GazeZones(dwellSeconds = 1.5f)
    private var dwell = DwellTracker(gazeZones)

    private var zonesEnabled = true
    private var calibrating = false
    private var calibrationIndex = 0
    private var calibTargetSince = 0L
    private var zonesKey = ""
    private val calibLock = Any()

    private val requestPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) {
                startCamera()
            } else {
                setStatus(getString(R.string.permission_needed))
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        previewView = findViewById(R.id.previewView)
        overlay = findViewById(R.id.overlay)
        statusText = findViewById(R.id.statusText)
        detailText = findViewById(R.id.detailText)
        actionButton = findViewById(R.id.actionButton)
        layoutButton = findViewById(R.id.layoutButton)
        minigamesButton = findViewById(R.id.minigamesButton)
        gamefaceButton = findViewById(R.id.gamefaceButton)
        zonesSwitch = findViewById(R.id.zonesSwitch)

        calibration.load(this)
        actionButton.setOnClickListener { onActionClicked() }
        layoutButton.setOnClickListener { onLayoutClicked() }
        minigamesButton.setOnClickListener { openMinigames() }
        gamefaceButton.setOnClickListener { openGameface() }
        zonesSwitch.setOnCheckedChangeListener { _, checked ->
            zonesEnabled = checked
            zonesKey = ""
            dwell.reset()
            overlay.setDwell(null, 0f)
            refreshZones()
        }
        overlay.isClickable = false
        setStatus(getString(R.string.status_idle))

        installFaceHelper()
        ensureCameraPermission()
    }

    private fun installFaceHelper() {
        try {
            faceHelper = FaceLandmarkerHelper(this) { result -> onFaceResult(result) }
        } catch (t: Throwable) {
            Log.e(TAG, "Could not create FaceLandmarker", t)
            setStatus("Model loading failed: ${t.message}")
        }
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
                val preview = Preview.Builder().build()
                preview.setSurfaceProvider(previewView.surfaceProvider)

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
                    if (helper != null) {
                        helper.detect(imageProxy)
                    } else {
                        imageProxy.close()
                    }
                }

                cameraProvider?.unbindAll()
                cameraProvider?.bindToLifecycle(
                    this,
                    CameraSelector.DEFAULT_FRONT_CAMERA,
                    preview,
                    analysis
                )
                cameraStarting = false
                cameraStarted = true
                setStatus(getString(R.string.permission_granted))
            } catch (t: Throwable) {
                cameraStarting = false
                Log.e(TAG, "Camera start failed", t)
                setStatus("Camera error: ${t.message}")
            }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun onFaceResult(result: FaceLandmarkerResult) {
        val sample = estimator.estimate(result)
        if (handleCalibrationFrame(sample)) return

        if (!sample.facePresent) {
            runOnUiThread {
                overlay.setGaze(null, null)
                overlay.setDwell(null, 0f)
                overlay.setStatus(getString(R.string.no_face))
                statusText.text = getString(R.string.no_face)
                detailText.text = ""
                dwell.reset()
            }
            return
        }

        val mapped = calibration.map(sample.rawX, sample.rawY)
        val width = overlay.width.toFloat()
        val height = overlay.height.toFloat()
        if (width <= 0f || height <= 0f) return
        val gx = mapped.first * width
        val gy = mapped.second * height

        if (!zonesEnabled || !calibration.fitted) {
            runOnUiThread {
                refreshZones()
                overlay.setGaze(gx, gy)
                overlay.setDwell(null, 0f)
                val text = if (calibration.fitted) getString(R.string.tracking) else "Preview (calibrate for accuracy)"
                overlay.setStatus(text)
                statusText.text = text
                detailText.text = "nose (${fmt(sample.rawX)}, ${fmt(sample.rawY)})"
            }
            return
        }

        val now = SystemClock.uptimeMillis()
        val dwellResult = dwell.update(gx, gy, width, height, now)
        val zone = dwellResult.zone
        val center = zone?.let { gazeZones.zoneCenter(it, width, height) }

        runOnUiThread {
            refreshZones()
            if (center != null) {
                overlay.setGaze(center.first, center.second)
            } else {
                overlay.setGaze(gx, gy)
            }
            overlay.setDwell(zone, dwellResult.progress)
            val zoneLabel = zone?.let { formatZoneIndex(it) } ?: "-"
            val text = if (dwellResult.shouldTrigger && zone != null) {
                "Dwell triggered $zoneLabel"
            } else {
                getString(R.string.tracking)
            }
            overlay.setStatus(text)
            statusText.text = text
            detailText.text = "zone=$zoneLabel progress=${(dwellResult.progress * 100).toInt()}%  nose (${fmt(sample.rawX)}, ${fmt(sample.rawY)})"
        }
    }

    private fun handleCalibrationFrame(sample: GazeSample): Boolean {
        synchronized(calibLock) {
            if (!calibrating) return false

            if (!sample.facePresent) {
                calibTargetSince = 0L
                calibration.clearSamples(calibrationIndex)
                runOnUiThread {
                    overlay.setGaze(null, null)
                    overlay.setStatus(getString(R.string.no_face))
                    statusText.text = getString(R.string.no_face)
                    detailText.text = "Center your face in the camera with good light"
                }
                return true
            }

            val now = SystemClock.uptimeMillis()
            if (calibTargetSince == 0L) calibTargetSince = now
            val elapsed = now - calibTargetSince
            val targetMs = Calibration.SETTLE_MS + Calibration.COLLECT_MS

            if (elapsed >= Calibration.SETTLE_MS) {
                calibration.addSample(calibrationIndex, sample.rawX, sample.rawY)
            }

            if (elapsed >= targetMs) {
                calibrationIndex++
                calibTargetSince = 0L
                if (calibrationIndex >= Calibration.TARGETS.size) {
                    val ok = calibration.finish()
                    calibrating = false
                    if (ok) calibration.save(this)
                    runOnUiThread { finishCalibrationUi(ok) }
                    return true
                }
                val index = calibrationIndex
                val target = Calibration.TARGETS[index]
                runOnUiThread {
                    overlay.setCalibrationState(true, index, Calibration.TARGETS.size, target, 0f)
                    overlay.setGaze(null, null)
                    overlay.setStatus("Calibrating ${index + 1}/${Calibration.TARGETS.size}: point with your nose")
                    statusText.text = "Move your head slowly toward the green target"
                    detailText.text = "Target ${index + 1} of ${Calibration.TARGETS.size}"
                }
                return true
            }

            val index = calibrationIndex
            val progress = (elapsed.toFloat() / targetMs).coerceIn(0f, 1f)
            val target = Calibration.TARGETS[index]
            runOnUiThread {
                if (calibrating) {
                    overlay.setCalibrationState(true, index, Calibration.TARGETS.size, target, progress)
                    overlay.setGaze(null, null)
                    overlay.setStatus("Calibrating ${index + 1}/${Calibration.TARGETS.size}: hold still")
                    statusText.text = "Point with your nose at the green target"
                    detailText.text = "Target ${index + 1}/${Calibration.TARGETS.size} · samples=${calibration.sampleCount(index)}"
                }
            }
            return true
        }
    }

    private fun onActionClicked() {
        if (!calibrating) startCalibration()
    }

    private fun startCalibration() {
        synchronized(calibLock) {
            calibration.clear()
            calibrating = true
            calibrationIndex = 0
            calibTargetSince = 0L
            zonesKey = ""
            dwell.reset()
            dwell = DwellTracker(gazeZones)
        }
        actionButton.isEnabled = false
        layoutButton.isEnabled = false
        actionButton.text = "Calibrating..."
        overlay.setCalibrationState(
            true,
            0,
            Calibration.TARGETS.size,
            Calibration.TARGETS[0],
            0f
        )
        overlay.setDwell(null, 0f)
        overlay.setGaze(null, null)
        setStatus("Calibration: point with your nose at each green target")
        statusText.text = "Move your head slowly toward the green target"
        detailText.text = "5 targets, about 9 seconds total"
    }

    private fun finishCalibrationUi(success: Boolean) {
        actionButton.isEnabled = true
        layoutButton.isEnabled = true
        actionButton.text = getString(R.string.btn_calibrate)
        overlay.setCalibrationState(false)
        zonesKey = ""
        if (success) {
            dwell = DwellTracker(gazeZones)
            refreshZones()
            setStatus(getString(R.string.calibration_done))
        } else {
            setStatus("Calibration failed: move your head further toward each target")
        }
    }

    private fun onLayoutClicked() {
        gazeZones.cycleLayout()
        zonesKey = ""
        dwell.reset()
        refreshZones()
        setStatus("Layout ${gazeZones.layout}")
    }

    private fun openMinigames() {
        cameraProvider?.unbindAll()
        cameraStarted = false
        cameraStarting = false
        startActivity(Intent(this, MinigamesActivity::class.java))
    }

    private fun openGameface() {
        Log.i(TAG, "openGameface called")
        cameraProvider?.unbindAll()
        cameraStarted = false
        cameraStarting = false

        val launch = packageManager.getLaunchIntentForPackage(GAMEFACE_PACKAGE)
        if (launch != null) {
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            try {
                startActivity(launch)
            } catch (t: Throwable) {
                Log.e(TAG, "Could not launch GameFace", t)
                Toast.makeText(this, R.string.gameface_launch_failed, Toast.LENGTH_LONG).show()
                setStatus(getString(R.string.gameface_launch_failed))
            }
            return
        }

        installGameface()
    }

    private fun installGameface() {
        Log.i(TAG, "installGameface called")
        try {
            val apk = File(cacheDir, "gameface.apk")
            assets.open(GAMEFACE_ASSET).use { input ->
                FileOutputStream(apk).use { output ->
                    input.copyTo(output)
                }
            }
            val uri = FileProvider.getUriForFile(this, "$packageName.fileprovider", apk)
            val intent = Intent(Intent.ACTION_VIEW).apply {
                setDataAndType(uri, "application/vnd.android.package-archive")
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            startActivity(intent)
            Toast.makeText(this, R.string.gameface_install_started, Toast.LENGTH_LONG).show()
            setStatus(getString(R.string.gameface_install_started))
        } catch (t: Throwable) {
            Log.e(TAG, "Could not install GameFace", t)
            Toast.makeText(this, R.string.gameface_install_failed, Toast.LENGTH_LONG).show()
            setStatus(getString(R.string.gameface_install_failed))
        }
    }

    override fun onResume() {
        super.onResume()
        if (::previewView.isInitialized &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA)
            == PackageManager.PERMISSION_GRANTED
        ) {
            startCamera()
        }
    }

    private fun refreshZones() {
        val width = overlay.width
        val height = overlay.height
        if (width <= 0 || height <= 0) return
        val key = "${width}x${height}:${gazeZones.layout}:$zonesEnabled"
        if (key == zonesKey) return
        zonesKey = key
        overlay.setShowZones(zonesEnabled)
        overlay.setZones(
            if (zonesEnabled) {
                gazeZones.rects(width.toFloat(), height.toFloat())
            } else {
                emptyList()
            }
        )
    }

    private fun setStatus(text: String) {
        statusText.text = text
        overlay.setStatus(text)
    }

    private fun fmt(value: Float): String = String.format("%.2f", value)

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
        private const val TAG = "MainActivity"
        private const val GAMEFACE_PACKAGE = "com.google.projectgameface"
        private const val GAMEFACE_ASSET = "gameface.apk"
    }
}
