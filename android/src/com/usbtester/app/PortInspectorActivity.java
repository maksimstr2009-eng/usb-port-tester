package com.usbtester.app;

import android.Manifest;
import android.app.Activity;
import android.content.ContentValues;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.SurfaceTexture;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.HandlerThread;
import android.provider.MediaStore;
import android.util.Range;
import android.view.Gravity;
import android.view.Surface;
import android.view.TextureView;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.util.Collections;
import java.util.Locale;

/**
 * Macro USB-C Port Inspector: Camera2 rear preview, 1x-8x zoom, Torch toggle, crosshair,
 * and PNG snapshot saving to Gallery (no legacy storage permission required on Android 10+).
 */
public class PortInspectorActivity extends Activity {
    private static final int REQ_CAMERA = 601;

    private TextureView textureView;
    private TextView tvZoomLabel;
    private Button btnTorch;
    private CameraDevice cameraDevice;
    private CameraCaptureSession captureSession;
    private CaptureRequest.Builder previewBuilder;
    private HandlerThread bgThread;
    private Handler bgHandler;
    private Rect sensorArraySize;
    private float maxZoom = 4.0f;
    private float currentZoom = 1.0f;
    private boolean torchOn = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        AppStrings.init(this);
        setContentView(buildUi());

        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
        }
    }

    private View buildUi() {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);

        textureView = new TextureView(this);
        root.addView(textureView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // Subtle crosshair overlay
        View crosshair = new View(this) {
            private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

            @Override
            protected void onDraw(Canvas canvas) {
                super.onDraw(canvas);
                int cx = getWidth() / 2;
                int cy = getHeight() / 2;
                int rw = Math.min(getWidth() * 3 / 4, 720);
                int rh = rw / 3;
                paint.setColor(Color.parseColor("#8038BDF8"));
                paint.setStyle(Paint.Style.STROKE);
                paint.setStrokeWidth(4f);
                canvas.drawRoundRect(cx - rw / 2f, cy - rh / 2f, cx + rw / 2f, cy + rh / 2f, 48f, 48f, paint);
                canvas.drawLine(cx - 24, cy, cx + 24, cy, paint);
                canvas.drawLine(cx, cy - 24, cx, cy + 24, paint);
            }
        };
        root.addView(crosshair, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // Top bar
        LinearLayout topBar = new LinearLayout(this);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setBackgroundColor(Color.parseColor("#AA0F172A"));
        topBar.setPadding(32, 36, 32, 24);
        TextView tvTitle = new TextView(this);
        tvTitle.setText(AppStrings.t("insp_title"));
        tvTitle.setTextColor(Color.WHITE);
        tvTitle.setTextSize(16);
        tvTitle.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        topBar.addView(tvTitle);

        Button btnClose = new Button(this);
        btnClose.setText(AppStrings.t("insp_close"));
        btnClose.setAllCaps(false);
        btnClose.setTextColor(Color.WHITE);
        btnClose.setBackgroundResource(R.drawable.bg_btn_secondary);
        btnClose.setOnClickListener(v -> finish());
        topBar.addView(btnClose);
        root.addView(topBar, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP));

        // Bottom controls
        LinearLayout bot = new LinearLayout(this);
        bot.setOrientation(LinearLayout.VERTICAL);
        bot.setBackgroundColor(Color.parseColor("#CC0F172A"));
        bot.setPadding(32, 24, 32, 40);

        tvZoomLabel = new TextView(this);
        tvZoomLabel.setTextColor(Color.parseColor("#38BDF8"));
        tvZoomLabel.setTextSize(13);
        tvZoomLabel.setText(String.format(Locale.ROOT, AppStrings.t("insp_zoom"), 1.0f));
        bot.addView(tvZoomLabel);

        SeekBar seekZoom = new SeekBar(this);
        seekZoom.setMax(70); // 1.0x .. 8.0x
        seekZoom.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                currentZoom = Math.min(maxZoom, 1.0f + progress / 10.0f);
                tvZoomLabel.setText(String.format(Locale.ROOT, AppStrings.t("insp_zoom"), currentZoom));
                applyPreviewSettings();
            }
            @Override public void onStartTrackingTouch(SeekBar seekBar) {}
            @Override public void onStopTrackingTouch(SeekBar seekBar) {}
        });
        bot.addView(seekZoom);

        LinearLayout btnRow = new LinearLayout(this);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams rl = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rl.topMargin = 20;
        btnRow.setLayoutParams(rl);

        btnTorch = new Button(this);
        btnTorch.setAllCaps(false);
        btnTorch.setTextColor(Color.WHITE);
        btnTorch.setBackgroundResource(R.drawable.bg_btn_secondary);
        btnTorch.setText(AppStrings.t("insp_torch_off"));
        btnTorch.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        btnTorch.setOnClickListener(v -> {
            torchOn = !torchOn;
            btnTorch.setText(AppStrings.t(torchOn ? "insp_torch_on" : "insp_torch_off"));
            applyPreviewSettings();
        });
        btnRow.addView(btnTorch);

        Button btnCapture = new Button(this);
        btnCapture.setAllCaps(false);
        btnCapture.setTextColor(Color.WHITE);
        btnCapture.setBackgroundResource(R.drawable.bg_btn_primary);
        btnCapture.setText(AppStrings.t("insp_capture"));
        LinearLayout.LayoutParams cl = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        cl.leftMargin = 16;
        btnCapture.setLayoutParams(cl);
        btnCapture.setOnClickListener(v -> saveSnapshot());
        btnRow.addView(btnCapture);

        bot.addView(btnRow);
        root.addView(bot, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM));

        return root;
    }

    @Override
    protected void onResume() {
        super.onResume();
        startBgThread();
        if (textureView.isAvailable()) {
            openCameraIfAllowed();
        } else {
            textureView.setSurfaceTextureListener(new TextureView.SurfaceTextureListener() {
                @Override public void onSurfaceTextureAvailable(SurfaceTexture s, int w, int h) { openCameraIfAllowed(); }
                @Override public void onSurfaceTextureSizeChanged(SurfaceTexture s, int w, int h) {}
                @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture s) { return true; }
                @Override public void onSurfaceTextureUpdated(SurfaceTexture s) {}
            });
        }
    }

    @Override
    protected void onPause() {
        closeCamera();
        stopBgThread();
        super.onPause();
    }

    @Override
    public void onRequestPermissionsResult(int req, String[] perms, int[] res) {
        super.onRequestPermissionsResult(req, perms, res);
        if (req == REQ_CAMERA) {
            if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) {
                openCameraIfAllowed();
            } else {
                Toast.makeText(this, AppStrings.t("insp_perm_denied"), Toast.LENGTH_LONG).show();
                finish();
            }
        }
    }

    private void startBgThread() {
        bgThread = new HandlerThread("InspectorCam");
        bgThread.start();
        bgHandler = new Handler(bgThread.getLooper());
    }

    private void stopBgThread() {
        if (bgThread != null) {
            bgThread.quitSafely();
            try { bgThread.join(500); } catch (InterruptedException ignored) {}
            bgThread = null;
            bgHandler = null;
        }
    }

    private void openCameraIfAllowed() {
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) return;
        CameraManager cm = (CameraManager) getSystemService(CAMERA_SERVICE);
        if (cm == null) return;
        try {
            String targetId = null;
            for (String id : cm.getCameraIdList()) {
                CameraCharacteristics cc = cm.getCameraCharacteristics(id);
                Integer facing = cc.get(CameraCharacteristics.LENS_FACING);
                if (facing != null && facing == CameraCharacteristics.LENS_FACING_BACK) {
                    targetId = id;
                    sensorArraySize = cc.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE);
                    if (Build.VERSION.SDK_INT >= 30) {
                        Range<Float> zr = cc.get(CameraCharacteristics.CONTROL_ZOOM_RATIO_RANGE);
                        if (zr != null) maxZoom = Math.min(8.0f, zr.getUpper());
                    } else {
                        Float mz = cc.get(CameraCharacteristics.SCALER_AVAILABLE_MAX_DIGITAL_ZOOM);
                        if (mz != null) maxZoom = Math.min(8.0f, Math.max(1.0f, mz));
                    }
                    break;
                }
            }
            if (targetId == null && cm.getCameraIdList().length > 0) targetId = cm.getCameraIdList()[0];
            if (targetId == null) return;

            cm.openCamera(targetId, new CameraDevice.StateCallback() {
                @Override
                public void onOpened(CameraDevice camera) {
                    cameraDevice = camera;
                    startPreview();
                }
                @Override public void onDisconnected(CameraDevice camera) { closeCamera(); }
                @Override public void onError(CameraDevice camera, int error) { closeCamera(); }
            }, bgHandler);
        } catch (CameraAccessException | SecurityException ignored) {}
    }

    private void startPreview() {
        if (cameraDevice == null || !textureView.isAvailable()) return;
        try {
            SurfaceTexture st = textureView.getSurfaceTexture();
            st.setDefaultBufferSize(1280, 720);
            Surface surface = new Surface(st);
            previewBuilder = cameraDevice.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
            previewBuilder.addTarget(surface);
            previewBuilder.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE);
            cameraDevice.createCaptureSession(Collections.singletonList(surface), new CameraCaptureSession.StateCallback() {
                @Override
                public void onConfigured(CameraCaptureSession session) {
                    captureSession = session;
                    applyPreviewSettings();
                }
                @Override public void onConfigureFailed(CameraCaptureSession session) {}
            }, bgHandler);
        } catch (CameraAccessException ignored) {}
    }

    private void applyPreviewSettings() {
        if (captureSession == null || previewBuilder == null) return;
        try {
            previewBuilder.set(CaptureRequest.FLASH_MODE,
                    torchOn ? CaptureRequest.FLASH_MODE_TORCH : CaptureRequest.FLASH_MODE_OFF);
            if (Build.VERSION.SDK_INT >= 30) {
                previewBuilder.set(CaptureRequest.CONTROL_ZOOM_RATIO, Math.max(1.0f, currentZoom));
            } else if (sensorArraySize != null) {
                int w = sensorArraySize.width();
                int h = sensorArraySize.height();
                int cw = (int) (w / Math.max(1.0f, currentZoom));
                int ch = (int) (h / Math.max(1.0f, currentZoom));
                int x = (w - cw) / 2;
                int y = (h - ch) / 2;
                previewBuilder.set(CaptureRequest.SCALER_CROP_REGION, new Rect(x, y, x + cw, y + ch));
            }
            captureSession.setRepeatingRequest(previewBuilder.build(), null, bgHandler);
        } catch (CameraAccessException ignored) {}
    }

    private void saveSnapshot() {
        Bitmap bmp = textureView.getBitmap();
        if (bmp == null) return;
        String fileName = "usb_port_" + System.currentTimeMillis() + ".png";
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                ContentValues cv = new ContentValues();
                cv.put(MediaStore.Images.Media.DISPLAY_NAME, fileName);
                cv.put(MediaStore.Images.Media.MIME_TYPE, "image/png");
                cv.put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/USBPortTester");
                Uri uri = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, cv);
                if (uri != null) {
                    try (OutputStream os = getContentResolver().openOutputStream(uri)) {
                        bmp.compress(Bitmap.CompressFormat.PNG, 100, os);
                    }
                }
            } else {
                File dir = getExternalFilesDir(Environment.DIRECTORY_PICTURES);
                if (dir != null && !dir.exists()) dir.mkdirs();
                File out = new File(dir, fileName);
                try (FileOutputStream fos = new FileOutputStream(out)) {
                    bmp.compress(Bitmap.CompressFormat.PNG, 100, fos);
                }
            }
            Toast.makeText(this, AppStrings.t("insp_saved"), Toast.LENGTH_SHORT).show();
        } catch (Exception e) {
            Toast.makeText(this, String.format(Locale.ROOT, AppStrings.t("insp_save_err"), e.getMessage()), Toast.LENGTH_LONG).show();
        }
    }

    private void closeCamera() {
        if (captureSession != null) {
            try { captureSession.close(); } catch (Exception ignored) {}
            captureSession = null;
        }
        if (cameraDevice != null) {
            try { cameraDevice.close(); } catch (Exception ignored) {}
            cameraDevice = null;
        }
    }
}
