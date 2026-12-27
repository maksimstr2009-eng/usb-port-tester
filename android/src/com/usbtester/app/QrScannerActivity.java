package com.usbtester.app;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ImageFormat;
import android.graphics.Paint;
import android.graphics.SurfaceTexture;
import android.graphics.Typeface;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.media.Image;
import android.media.ImageReader;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.view.Gravity;
import android.view.Surface;
import android.view.TextureView;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.TextView;

import com.google.zxing.BinaryBitmap;
import com.google.zxing.DecodeHintType;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.Result;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

import java.nio.ByteBuffer;
import java.util.Arrays;
import java.util.EnumMap;
import java.util.Map;

/**
 * Lightweight built-in Camera2 + ZXing QR code scanner (no Google Play Services).
 * Returns scanned URI string in EXTRA_QR_RESULT.
 */
public class QrScannerActivity extends Activity {
    public static final String EXTRA_QR_RESULT = "qr_result";
    private static final int REQ_CAMERA = 401;

    private TextureView textureView;
    private CameraDevice cameraDevice;
    private CameraCaptureSession captureSession;
    private ImageReader imageReader;
    private HandlerThread bgThread;
    private Handler bgHandler;
    private final QRCodeReader qrReader = new QRCodeReader();
    private final Map<DecodeHintType, Object> hints = new EnumMap<>(DecodeHintType.class);
    private volatile boolean decoded = false;
    private long lastDecodeMs = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        hints.put(DecodeHintType.TRY_HARDER, Boolean.TRUE);
        setContentView(buildUi());

        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
        } else {
            initTextureListener();
        }
    }

    private View buildUi() {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);

        textureView = new TextureView(this);
        root.addView(textureView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        View overlay = new View(this) {
            private final Paint dimPaint = new Paint();
            private final Paint cornerPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
            {
                dimPaint.setColor(0x88000000);
                cornerPaint.setColor(0xFF38BDF8);
                cornerPaint.setStyle(Paint.Style.STROKE);
                cornerPaint.setStrokeWidth(8f);
            }
            @Override
            protected void onDraw(Canvas c) {
                int w = getWidth();
                int h = getHeight();
                int box = (int) (Math.min(w, h) * 0.65f);
                int left = (w - box) / 2;
                int top = (h - box) / 2;
                int right = left + box;
                int bottom = top + box;
                c.drawRect(0, 0, w, top, dimPaint);
                c.drawRect(0, bottom, w, h, dimPaint);
                c.drawRect(0, top, left, bottom, dimPaint);
                c.drawRect(right, top, w, bottom, dimPaint);
                c.drawRect(left, top, right, bottom, cornerPaint);
            }
        };
        root.addView(overlay, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        TextView title = new TextView(this);
        title.setText(AppStrings.t("qr_title"));
        title.setTextColor(Color.WHITE);
        title.setTextSize(16);
        title.setTypeface(null, Typeface.BOLD);
        title.setGravity(Gravity.CENTER);
        title.setPadding(24, 64, 24, 24);
        FrameLayout.LayoutParams tLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP);
        root.addView(title, tLp);

        Button cancel = new Button(this);
        cancel.setText(AppStrings.t("qr_cancel"));
        cancel.setAllCaps(false);
        cancel.setTextColor(Color.WHITE);
        cancel.setBackgroundResource(R.drawable.bg_btn_secondary);
        cancel.setPadding(48, 20, 48, 20);
        cancel.setOnClickListener(v -> finish());
        FrameLayout.LayoutParams bLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        bLp.bottomMargin = 72;
        root.addView(cancel, bLp);

        return root;
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_CAMERA && grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
            initTextureListener();
        } else {
            Intent res = new Intent();
            res.putExtra("error", AppStrings.t("qr_perm_denied"));
            setResult(RESULT_CANCELED, res);
            finish();
        }
    }

    private void initTextureListener() {
        startBgThread();
        if (textureView.isAvailable()) {
            openCamera();
        } else {
            textureView.setSurfaceTextureListener(new TextureView.SurfaceTextureListener() {
                @Override
                public void onSurfaceTextureAvailable(SurfaceTexture surface, int width, int height) {
                    openCamera();
                }
                @Override public void onSurfaceTextureSizeChanged(SurfaceTexture s, int w, int h) {}
                @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture s) { return true; }
                @Override public void onSurfaceTextureUpdated(SurfaceTexture s) {}
            });
        }
    }

    private void startBgThread() {
        if (bgThread != null) return;
        bgThread = new HandlerThread("QrCameraBg");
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

    private void openCamera() {
        CameraManager mgr = (CameraManager) getSystemService(Context.CAMERA_SERVICE);
        if (mgr == null) return;
        try {
            String backId = null;
            for (String id : mgr.getCameraIdList()) {
                CameraCharacteristics ch = mgr.getCameraCharacteristics(id);
                Integer facing = ch.get(CameraCharacteristics.LENS_FACING);
                if (facing != null && facing == CameraCharacteristics.LENS_FACING_BACK) {
                    backId = id;
                    break;
                }
            }
            if (backId == null && mgr.getCameraIdList().length > 0) {
                backId = mgr.getCameraIdList()[0];
            }
            if (backId == null) return;

            imageReader = ImageReader.newInstance(640, 480, ImageFormat.YUV_420_888, 2);
            imageReader.setOnImageAvailableListener(this::onImageAvailable, bgHandler);

            mgr.openCamera(backId, new CameraDevice.StateCallback() {
                @Override
                public void onOpened(CameraDevice camera) {
                    cameraDevice = camera;
                    startPreview();
                }
                @Override
                public void onDisconnected(CameraDevice camera) {
                    camera.close();
                    cameraDevice = null;
                }
                @Override
                public void onError(CameraDevice camera, int error) {
                    camera.close();
                    cameraDevice = null;
                }
            }, bgHandler);
        } catch (Exception ignored) {
            finish();
        }
    }

    private void startPreview() {
        if (cameraDevice == null || !textureView.isAvailable() || imageReader == null) return;
        try {
            SurfaceTexture st = textureView.getSurfaceTexture();
            st.setDefaultBufferSize(640, 480);
            Surface previewSurface = new Surface(st);
            Surface readerSurface = imageReader.getSurface();

            final CaptureRequest.Builder builder = cameraDevice.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
            builder.addTarget(previewSurface);
            builder.addTarget(readerSurface);
            builder.set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE);

            cameraDevice.createCaptureSession(Arrays.asList(previewSurface, readerSurface),
                    new CameraCaptureSession.StateCallback() {
                        @Override
                        public void onConfigured(CameraCaptureSession session) {
                            captureSession = session;
                            try {
                                session.setRepeatingRequest(builder.build(), null, bgHandler);
                            } catch (Exception ignored) {}
                        }
                        @Override
                        public void onConfigureFailed(CameraCaptureSession session) {}
                    }, bgHandler);
        } catch (Exception ignored) {}
    }

    private void onImageAvailable(ImageReader reader) {
        Image img = reader.acquireLatestImage();
        if (img == null) return;
        try {
            if (decoded) return;
            long now = System.currentTimeMillis();
            if (now - lastDecodeMs < 150) return;
            lastDecodeMs = now;

            Image.Plane yPlane = img.getPlanes()[0];
            ByteBuffer buf = yPlane.getBuffer();
            int width = img.getWidth();
            int height = img.getHeight();
            int rowStride = yPlane.getRowStride();

            byte[] yData = new byte[width * height];
            if (rowStride == width) {
                buf.get(yData, 0, Math.min(buf.remaining(), yData.length));
            } else {
                byte[] row = new byte[rowStride];
                for (int r = 0; r < height; r++) {
                    int rem = Math.min(rowStride, buf.remaining());
                    if (rem <= 0) break;
                    buf.get(row, 0, rem);
                    System.arraycopy(row, 0, yData, r * width, Math.min(width, rem));
                }
            }

            PlanarYUVLuminanceSource source = new PlanarYUVLuminanceSource(
                    yData, width, height, 0, 0, width, height, false);
            BinaryBitmap bitmap = new BinaryBitmap(new HybridBinarizer(source));
            try {
                Result res = qrReader.decode(bitmap, hints);
                if (res != null && res.getText() != null && !res.getText().isEmpty()) {
                    decoded = true;
                    final String text = res.getText();
                    runOnUiThread(() -> {
                        Intent out = new Intent();
                        out.putExtra(EXTRA_QR_RESULT, text);
                        setResult(RESULT_OK, out);
                        finish();
                    });
                }
            } catch (Exception ignored) {
                // Not found in this frame
            } finally {
                qrReader.reset();
            }
        } finally {
            img.close();
        }
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (captureSession != null) {
            try { captureSession.close(); } catch (Exception ignored) {}
        }
        if (cameraDevice != null) {
            try { cameraDevice.close(); } catch (Exception ignored) {}
        }
        if (imageReader != null) {
            try { imageReader.close(); } catch (Exception ignored) {}
        }
        stopBgThread();
    }
}
