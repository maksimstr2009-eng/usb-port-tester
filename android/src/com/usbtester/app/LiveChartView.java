package com.usbtester.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.view.View;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Lightweight rolling dual-series Canvas chart for Current (mA) and Voltage (mV).
 */
public class LiveChartView extends View {
    private static final int MAX_POINTS = 60;

    private final List<Integer> currentSamples = new ArrayList<>();
    private final List<Integer> voltageSamples = new ArrayList<>();

    private final Paint bgPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint borderPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint gridPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint currentPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint voltagePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint textPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint legendPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path linePath = new Path();
    private final RectF bgRect = new RectF();

    public LiveChartView(Context context) {
        super(context);
        float d = context.getResources().getDisplayMetrics().density;

        bgPaint.setColor(0xFF0F172A);
        bgPaint.setStyle(Paint.Style.FILL);
        borderPaint.setColor(0xFF334155);
        borderPaint.setStyle(Paint.Style.STROKE);
        borderPaint.setStrokeWidth(1f * d);
        gridPaint.setColor(0xFF1E293B);
        gridPaint.setStyle(Paint.Style.STROKE);
        gridPaint.setStrokeWidth(1f * d);

        currentPaint.setColor(0xFF38BDF8);
        currentPaint.setStyle(Paint.Style.STROKE);
        currentPaint.setStrokeWidth(2.4f * d);
        currentPaint.setStrokeJoin(Paint.Join.ROUND);

        voltagePaint.setColor(0xFFF59E0B);
        voltagePaint.setStyle(Paint.Style.STROKE);
        voltagePaint.setStrokeWidth(2.0f * d);
        voltagePaint.setStrokeJoin(Paint.Join.ROUND);

        textPaint.setColor(0xFF94A3B8);
        textPaint.setTextSize(11f * d);
        legendPaint.setTextSize(11.5f * d);
        legendPaint.setFakeBoldText(true);
    }

    public void addSample(int currentMa, int voltageMv) {
        if (currentSamples.size() >= MAX_POINTS) {
            currentSamples.remove(0);
            voltageSamples.remove(0);
        }
        currentSamples.add(currentMa);
        voltageSamples.add(voltageMv);
        invalidate();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        float d = getResources().getDisplayMetrics().density;
        int w = getWidth();
        int h = getHeight();
        if (w <= 0 || h <= 0) return;

        bgRect.set(0, 0, w, h);
        canvas.drawRoundRect(bgRect, 12f * d, 12f * d, bgPaint);
        canvas.drawRoundRect(bgRect, 12f * d, 12f * d, borderPaint);

        float padLeft = 10f * d, padRight = 10f * d, padTop = 26f * d, padBottom = 18f * d;
        float plotW = w - padLeft - padRight;
        float plotH = h - padTop - padBottom;

        for (int i = 0; i <= 3; i++) {
            float y = padTop + (plotH * i / 3f);
            canvas.drawLine(padLeft, y, padLeft + plotW, y, gridPaint);
        }

        if (currentSamples.size() < 2) {
            canvas.drawText(AppStrings.t("chart_waiting"), padLeft + 8f * d, padTop + plotH / 2f, textPaint);
            return;
        }

        int minC = Integer.MAX_VALUE, maxC = Integer.MIN_VALUE;
        int minV = Integer.MAX_VALUE, maxV = Integer.MIN_VALUE;
        for (int c : currentSamples) { if (c < minC) minC = c; if (c > maxC) maxC = c; }
        for (int v : voltageSamples) { if (v < minV) minV = v; if (v > maxV) maxV = v; }
        if (maxC - minC < 200) { minC -= 100; maxC += 100; } else { int p = (int) ((maxC - minC) * 0.12); minC -= p; maxC += p; }
        if (maxV - minV < 100) { minV -= 50; maxV += 50; } else { int p = (int) ((maxV - minV) * 0.12); minV -= p; maxV += p; }

        drawSeries(canvas, voltageSamples, minV, maxV, padLeft, padTop, plotW, plotH, voltagePaint);
        drawSeries(canvas, currentSamples, minC, maxC, padLeft, padTop, plotW, plotH, currentPaint);

        int lastC = currentSamples.get(currentSamples.size() - 1);
        int lastV = voltageSamples.get(voltageSamples.size() - 1);
        legendPaint.setColor(0xFF38BDF8);
        canvas.drawText(String.format(Locale.ROOT, "I: %+d %s", lastC, AppStrings.t("unit_ma")),
                padLeft, 17f * d, legendPaint);
        legendPaint.setColor(0xFFF59E0B);
        canvas.drawText(String.format(Locale.ROOT, "V: %d %s", lastV, AppStrings.t("unit_mv")),
                padLeft + plotW * 0.50f, 17f * d, legendPaint);
        canvas.drawText(String.format(Locale.ROOT, "min %d / max %d %s", minC, maxC, AppStrings.t("unit_ma")),
                padLeft, h - 5f * d, textPaint);
    }

    private void drawSeries(Canvas canvas, List<Integer> data, int min, int max,
                            float left, float top, float width, float height, Paint paint) {
        linePath.reset();
        float span = Math.max(1f, (float) (max - min));
        int count = data.size();
        for (int i = 0; i < count; i++) {
            float x = left + (width * i / Math.max(1, count - 1));
            float norm = (data.get(i) - min) / span;
            float y = top + height - (norm * height);
            if (i == 0) linePath.moveTo(x, y); else linePath.lineTo(x, y);
        }
        canvas.drawPath(linePath, paint);
    }
}
