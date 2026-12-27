package com.usbtester.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.List;
import java.util.Locale;

/**
 * USB Port Tester v2.0 Android Activity:
 *  - Tab 1: Port & Power (Charging metrics, Charger Analyzer, Live USB Controller Pins, Chart, Verdict)
 *  - Tab 2: PC Link (QR Scanner + Deep-link, Wi-Fi IP/UDP Beacon, Bluetooth Classic RFCOMM Server)
 *  - Tab 3: OTG / Phone-to-Phone (Host check, 5V VBUS draw, Samsung↔Samsung detector, D+/D- probe)
 */
public class MainActivity extends Activity implements TransportHub.Listener, OtgTester.Listener {
    private static final int POLL_MS = 500;
    private static final int REQ_QR_SCAN = 501;
    private static final int REQ_BT_PERMS = 502;
    private static final int REQ_NOTIF_PERM = 503;

    private PowerMonitor powerMonitor;
    private UsbStateMonitor usbStateMonitor;
    private OtgTester otgTester;
    private TransportHub transportHub;
    private final Handler uiHandler = new Handler(Looper.getMainLooper());

    private boolean pcConnected = false;
    private String pcTransport = TransportHub.TRANSPORT_NONE;
    private int activeTab = 0;
    private String activeTestKey = "";
    private int activeTestPct = -1;

    // Synced verdict state
    private boolean hasSyncedVerdict = false;
    private String verdictLevel = "NEUTRAL";
    private String verdictTitleUk = "", verdictTitleEn = "";
    private String verdictSummaryUk = "", verdictSummaryEn = "";
    private String verdictLinkSpeed = "";
    private double verdictWriteMbps = 0, verdictReadMbps = 0;

    // OTG state
    private int otgBaselineMa = 0;
    private boolean hasOtgBaseline = false;

    // v3.0 state
    private boolean vibOnDropEnabled = true;
    private int lastObservedFlaps = 0;
    private String latestUpdateUrl = "";

    // Header & Tabs
    private TextView tvTitle, tvConnBadge;
    private Button btnLang, btnTabPower, btnTabLink, btnTabOtg;
    private LinearLayout panelPower, panelLink, panelOtg;

    // Tab 1: Power & USB Controller
    private TextView lblCurrent, valCurrent, lblVoltage, valVoltage;
    private TextView lblPower, valPower, lblTemp, valTemp;
    private TextView lblBattery, valBattery, lblPlug, valPlug;
    private TextView tvAnalyzerTitle, tvAnalyzerStats;
    private Button btnAnalyzerReset;
    private TextView tvStressTitle, tvStressStatus;
    private Button btnStress1m, btnStress3m, btnStress5m, btnStressStop, btnPortInspector;
    private TextView tvUsbCtrlTitle, chipVbus, chipUsbState, chipUsbConf, chipFlaps;
    private TextView tvChartTitle, tvVerdictSection, tvVerdictTitle, tvVerdictDesc, tvVerdictMetrics;
    private LinearLayout cardVerdict;
    private ProgressBar progressActiveTest;
    private TextView tvActiveTest;
    private LiveChartView chartView;
    private TextView tvDeviceTitle, tvDeviceDetails;

    // Tab 2: PC Link (Wi-Fi / BT / QR)
    private TextView tvLinkQrTitle, tvLinkQrDesc, tvLinkFeedback;
    private Button btnScanQr;
    private TextView tvLinkWifiTitle, tvLinkWifiIp;
    private EditText etPcIp;
    private Button btnConnectPcIp;
    private TextView tvLinkBtTitle, tvLinkBtStatus, tvLinkBtHint;
    private Button btnEnableBt;
    private TextView tvFgsTitle, tvUpdateStatus;
    private Button btnToggleFgs, btnToggleVib, btnCheckUpdate, btnOpenUpdate;

    // Tab 3: OTG / Phone-to-Phone
    private TextView tvOtgTitle, tvOtgSupportBadge, tvOtgHint;
    private TextView tvOtgVbusTitle, tvOtgVbusInfo, tvOtgVbusStatus;
    private TextView tvOtgDevicesTitle, tvOtgProbeResult;
    private LinearLayout otgDevicesContainer;
    private Button btnOtgProbe, btnOtgRefresh, btnOtgBaseline;

    private final Runnable pollTask = new Runnable() {
        @Override
        public void run() {
            updatePowerAndUsbUi();
            updateLinkTabUi();
            updateOtgVbusUi();
            uiHandler.postDelayed(this, POLL_MS);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        AppStrings.init(this);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        powerMonitor = new PowerMonitor(this);
        usbStateMonitor = new UsbStateMonitor(this);
        otgTester = new OtgTester(this, this);
        transportHub = new TransportHub(this, powerMonitor, usbStateMonitor, otgTester, this);

        setContentView(buildRootLayout());
        applyStrings();
        updatePowerAndUsbUi();
        updateLinkTabUi();
        refreshOtgList();

        usbStateMonitor.register();
        otgTester.register();
        transportHub.start();

        handleIncomingIntent(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleIncomingIntent(intent);
    }

    private void handleIncomingIntent(Intent intent) {
        if (intent == null) return;
        Uri data = intent.getData();
        if (data != null && "usbtester".equals(data.getScheme())) {
            switchTab(1);
            transportHub.connectFromQrUri(data);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        uiHandler.removeCallbacks(pollTask);
        uiHandler.post(pollTask);
        refreshOtgList();
    }

    @Override
    protected void onPause() {
        super.onPause();
        uiHandler.removeCallbacks(pollTask);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        uiHandler.removeCallbacks(pollTask);
        if (usbStateMonitor != null) usbStateMonitor.unregister();
        if (otgTester != null) otgTester.unregister();
        if (transportHub != null) transportHub.stop();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_QR_SCAN) {
            if (resultCode == RESULT_OK && data != null) {
                String raw = data.getStringExtra(QrScannerActivity.EXTRA_QR_RESULT);
                if (raw != null && !raw.isEmpty()) {
                    try {
                        Uri uri = Uri.parse(raw);
                        if ("usbtester".equals(uri.getScheme())) {
                            transportHub.connectFromQrUri(uri);
                        } else {
                            transportHub.connectReverseToPc(raw.trim(), TransportHub.QR_REVERSE_PORT, null);
                        }
                    } catch (Exception e) {
                        onLinkFeedback("FAIL", e.getMessage());
                    }
                }
            } else if (data != null && data.hasExtra("error")) {
                onLinkFeedback("WARN", data.getStringExtra("error"));
            }
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_BT_PERMS) {
            transportHub.startBluetoothServerIfPermitted();
            updateLinkTabUi();
        }
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private View buildRootLayout() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#0B1120"));
        root.setLayoutParams(new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // Top Header
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setBackgroundColor(Color.parseColor("#0F172A"));
        header.setPadding(dp(14), dp(12), dp(14), dp(12));

        LinearLayout titleCol = new LinearLayout(this);
        titleCol.setOrientation(LinearLayout.VERTICAL);
        titleCol.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        tvTitle = new TextView(this);
        tvTitle.setTextColor(Color.parseColor("#F8FAFC"));
        tvTitle.setTextSize(18);
        tvTitle.setTypeface(null, Typeface.BOLD);
        titleCol.addView(tvTitle);

        tvConnBadge = new TextView(this);
        tvConnBadge.setTextSize(12);
        tvConnBadge.setPadding(dp(10), dp(3), dp(10), dp(3));
        tvConnBadge.setBackgroundResource(R.drawable.bg_badge_neutral);
        tvConnBadge.setTextColor(Color.parseColor("#CBD5E1"));
        LinearLayout.LayoutParams badgeLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        badgeLp.topMargin = dp(4);
        tvConnBadge.setLayoutParams(badgeLp);
        titleCol.addView(tvConnBadge);
        header.addView(titleCol);

        btnLang = new Button(this);
        btnLang.setAllCaps(false);
        btnLang.setTextSize(13);
        btnLang.setTypeface(null, Typeface.BOLD);
        btnLang.setTextColor(Color.parseColor("#38BDF8"));
        btnLang.setBackgroundResource(R.drawable.bg_btn_secondary);
        btnLang.setPadding(dp(12), dp(6), dp(12), dp(6));
        btnLang.setOnClickListener(v -> {
            AppStrings.toggleLang(MainActivity.this);
            applyStrings();
            updatePowerAndUsbUi();
            updateLinkTabUi();
            refreshOtgList();
        });
        header.addView(btnLang);
        root.addView(header);

        // 3 Tabs
        LinearLayout tabs = new LinearLayout(this);
        tabs.setOrientation(LinearLayout.HORIZONTAL);
        tabs.setPadding(dp(10), dp(8), dp(10), dp(6));

        btnTabPower = makeTabButton(0);
        btnTabLink = makeTabButton(1);
        btnTabOtg = makeTabButton(2);
        tabs.addView(btnTabPower);
        tabs.addView(btnTabLink);
        tabs.addView(btnTabOtg);
        root.addView(tabs);

        ScrollView scroll = new ScrollView(this);
        scroll.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        scroll.setFillViewport(true);

        LinearLayout host = new LinearLayout(this);
        host.setOrientation(LinearLayout.VERTICAL);
        host.setPadding(dp(12), dp(4), dp(12), dp(20));

        panelPower = buildPowerPanel();
        panelLink = buildLinkPanel();
        panelOtg = buildOtgPanel();
        panelLink.setVisibility(View.GONE);
        panelOtg.setVisibility(View.GONE);

        host.addView(panelPower);
        host.addView(panelLink);
        host.addView(panelOtg);
        scroll.addView(host);
        root.addView(scroll);

        updateTabStyles();
        return root;
    }

    private Button makeTabButton(final int idx) {
        Button b = new Button(this);
        b.setAllCaps(false);
        b.setTextSize(12);
        b.setTypeface(null, Typeface.BOLD);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(40), 1f);
        if (idx > 0) lp.leftMargin = dp(6);
        b.setLayoutParams(lp);
        b.setOnClickListener(v -> switchTab(idx));
        return b;
    }

    private LinearLayout buildPowerPanel() {
        LinearLayout p = new LinearLayout(this);
        p.setOrientation(LinearLayout.VERTICAL);

        LinearLayout row1 = makeRow();
        TextView[] c1 = makeMetricCard(row1, "#38BDF8", true); lblCurrent = c1[0]; valCurrent = c1[1];
        TextView[] c2 = makeMetricCard(row1, "#F59E0B", false); lblVoltage = c2[0]; valVoltage = c2[1];
        p.addView(row1);

        LinearLayout row2 = makeRow();
        TextView[] c3 = makeMetricCard(row2, "#22C55E", true); lblPower = c3[0]; valPower = c3[1];
        TextView[] c4 = makeMetricCard(row2, "#E2E8F0", false); lblTemp = c4[0]; valTemp = c4[1];
        p.addView(row2);

        LinearLayout row3 = makeRow();
        TextView[] c5 = makeMetricCard(row3, "#A78BFA", true); lblBattery = c5[0]; valBattery = c5[1];
        TextView[] c6 = makeMetricCard(row3, "#38BDF8", false); lblPlug = c6[0]; valPlug = c6[1];
        p.addView(row3);

        // Live Phone USB Controller Line State Card
        LinearLayout ctrlCard = makeCard();
        tvUsbCtrlTitle = makeSectionLabel(ctrlCard);
        LinearLayout chipRow = new LinearLayout(this);
        chipRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams crLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        crLp.topMargin = dp(8);
        chipRow.setLayoutParams(crLp);
        chipVbus = makePinChip(chipRow, true);
        chipUsbState = makePinChip(chipRow, false);
        chipUsbConf = makePinChip(chipRow, false);
        chipFlaps = makePinChip(chipRow, false);
        ctrlCard.addView(chipRow);
        p.addView(ctrlCard);

        // Charger Analyzer Card
        LinearLayout anCard = makeCard();
        LinearLayout anTop = new LinearLayout(this);
        anTop.setOrientation(LinearLayout.HORIZONTAL);
        anTop.setGravity(Gravity.CENTER_VERTICAL);
        tvAnalyzerTitle = new TextView(this);
        tvAnalyzerTitle.setTextColor(Color.parseColor("#94A3B8"));
        tvAnalyzerTitle.setTextSize(12);
        tvAnalyzerTitle.setTypeface(null, Typeface.BOLD);
        tvAnalyzerTitle.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        anTop.addView(tvAnalyzerTitle);

        btnAnalyzerReset = new Button(this);
        btnAnalyzerReset.setAllCaps(false);
        btnAnalyzerReset.setTextSize(11);
        btnAnalyzerReset.setTextColor(Color.parseColor("#38BDF8"));
        btnAnalyzerReset.setBackgroundResource(R.drawable.bg_btn_secondary);
        btnAnalyzerReset.setPadding(dp(10), dp(4), dp(10), dp(4));
        btnAnalyzerReset.setOnClickListener(v -> {
            powerMonitor.resetAnalyzer();
            usbStateMonitor.resetFlaps();
            updatePowerAndUsbUi();
        });
        anTop.addView(btnAnalyzerReset);
        anCard.addView(anTop);

        tvAnalyzerStats = new TextView(this);
        tvAnalyzerStats.setTextColor(Color.parseColor("#E2E8F0"));
        tvAnalyzerStats.setTextSize(12);
        tvAnalyzerStats.setTypeface(Typeface.MONOSPACE);
        LinearLayout.LayoutParams asLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        asLp.topMargin = dp(6);
        tvAnalyzerStats.setLayoutParams(asLp);
        anCard.addView(tvAnalyzerStats);
        p.addView(anCard);

        // v3.0 Power & Thermal Stress Test + Macro Port Inspector Card
        LinearLayout stressCard = makeCard();
        tvStressTitle = makeSectionLabel(stressCard);
        LinearLayout sRow = new LinearLayout(this);
        sRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams srLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        srLp.topMargin = dp(8);
        sRow.setLayoutParams(srLp);
        btnStress1m = makeSmallStressBtn(sRow, 60, true);
        btnStress3m = makeSmallStressBtn(sRow, 180, false);
        btnStress5m = makeSmallStressBtn(sRow, 300, false);
        btnStressStop = new Button(this);
        btnStressStop.setAllCaps(false);
        btnStressStop.setTextSize(12);
        btnStressStop.setTextColor(Color.parseColor("#FCA5A5"));
        btnStressStop.setBackgroundResource(R.drawable.bg_badge_fail);
        LinearLayout.LayoutParams stLp = new LinearLayout.LayoutParams(0, dp(36), 1f);
        stLp.leftMargin = dp(5);
        btnStressStop.setLayoutParams(stLp);
        btnStressStop.setOnClickListener(v -> {
            powerMonitor.stopStressTest();
            updatePowerAndUsbUi();
        });
        sRow.addView(btnStressStop);
        stressCard.addView(sRow);

        tvStressStatus = new TextView(this);
        tvStressStatus.setTextColor(Color.parseColor("#38BDF8"));
        tvStressStatus.setTextSize(12);
        LinearLayout.LayoutParams ssLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ssLp.topMargin = dp(6);
        tvStressStatus.setLayoutParams(ssLp);
        stressCard.addView(tvStressStatus);

        btnPortInspector = new Button(this);
        btnPortInspector.setAllCaps(false);
        btnPortInspector.setTextSize(13);
        btnPortInspector.setTypeface(null, Typeface.BOLD);
        btnPortInspector.setTextColor(Color.WHITE);
        btnPortInspector.setBackgroundResource(R.drawable.bg_btn_primary);
        LinearLayout.LayoutParams piLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(42));
        piLp.topMargin = dp(10);
        btnPortInspector.setLayoutParams(piLp);
        btnPortInspector.setOnClickListener(v -> {
            Intent i = new Intent(MainActivity.this, PortInspectorActivity.class);
            startActivity(i);
        });
        stressCard.addView(btnPortInspector);
        p.addView(stressCard);

        // Chart Card
        LinearLayout chartCard = makeCard();
        tvChartTitle = makeSectionLabel(chartCard);
        chartView = new LiveChartView(this);
        LinearLayout.LayoutParams chLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(155));
        chLp.topMargin = dp(8);
        chartView.setLayoutParams(chLp);
        chartCard.addView(chartView);
        p.addView(chartCard);

        // Verdict Card
        cardVerdict = makeCard();
        tvVerdictSection = makeSectionLabel(cardVerdict);
        tvVerdictTitle = new TextView(this);
        tvVerdictTitle.setTextColor(Color.parseColor("#F8FAFC"));
        tvVerdictTitle.setTextSize(15.5f);
        tvVerdictTitle.setTypeface(null, Typeface.BOLD);
        LinearLayout.LayoutParams vtLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        vtLp.topMargin = dp(6);
        tvVerdictTitle.setLayoutParams(vtLp);
        cardVerdict.addView(tvVerdictTitle);

        tvVerdictDesc = new TextView(this);
        tvVerdictDesc.setTextColor(Color.parseColor("#CBD5E1"));
        tvVerdictDesc.setTextSize(12.5f);
        LinearLayout.LayoutParams vdLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        vdLp.topMargin = dp(4);
        tvVerdictDesc.setLayoutParams(vdLp);
        cardVerdict.addView(tvVerdictDesc);

        tvVerdictMetrics = new TextView(this);
        tvVerdictMetrics.setTextColor(Color.parseColor("#94A3B8"));
        tvVerdictMetrics.setTextSize(12);
        tvVerdictMetrics.setTypeface(Typeface.MONOSPACE);
        tvVerdictMetrics.setVisibility(View.GONE);
        LinearLayout.LayoutParams vmLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        vmLp.topMargin = dp(6);
        tvVerdictMetrics.setLayoutParams(vmLp);
        cardVerdict.addView(tvVerdictMetrics);

        tvActiveTest = new TextView(this);
        tvActiveTest.setTextColor(Color.parseColor("#38BDF8"));
        tvActiveTest.setTextSize(12);
        tvActiveTest.setVisibility(View.GONE);
        cardVerdict.addView(tvActiveTest);

        progressActiveTest = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progressActiveTest.setMax(100);
        progressActiveTest.setVisibility(View.GONE);
        cardVerdict.addView(progressActiveTest);
        p.addView(cardVerdict);

        // Device footer
        LinearLayout devCard = makeCard();
        tvDeviceTitle = makeSectionLabel(devCard);
        tvDeviceDetails = new TextView(this);
        tvDeviceDetails.setTextColor(Color.parseColor("#CBD5E1"));
        tvDeviceDetails.setTextSize(11.5f);
        tvDeviceDetails.setTypeface(Typeface.MONOSPACE);
        LinearLayout.LayoutParams ddLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ddLp.topMargin = dp(4);
        tvDeviceDetails.setLayoutParams(ddLp);
        devCard.addView(tvDeviceDetails);
        p.addView(devCard);

        return p;
    }

    private LinearLayout buildLinkPanel() {
        LinearLayout p = new LinearLayout(this);
        p.setOrientation(LinearLayout.VERTICAL);

        // QR Card
        LinearLayout qrCard = makeCard();
        tvLinkQrTitle = makeSectionLabel(qrCard);
        tvLinkQrDesc = new TextView(this);
        tvLinkQrDesc.setTextColor(Color.parseColor("#CBD5E1"));
        tvLinkQrDesc.setTextSize(12.5f);
        LinearLayout.LayoutParams qdLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        qdLp.topMargin = dp(6);
        tvLinkQrDesc.setLayoutParams(qdLp);
        qrCard.addView(tvLinkQrDesc);

        btnScanQr = new Button(this);
        btnScanQr.setAllCaps(false);
        btnScanQr.setTextSize(14);
        btnScanQr.setTypeface(null, Typeface.BOLD);
        btnScanQr.setTextColor(Color.WHITE);
        btnScanQr.setBackgroundResource(R.drawable.bg_btn_primary);
        LinearLayout.LayoutParams sqLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(46));
        sqLp.topMargin = dp(10);
        btnScanQr.setLayoutParams(sqLp);
        btnScanQr.setOnClickListener(v -> {
            Intent i = new Intent(MainActivity.this, QrScannerActivity.class);
            startActivityForResult(i, REQ_QR_SCAN);
        });
        qrCard.addView(btnScanQr);

        tvLinkFeedback = new TextView(this);
        tvLinkFeedback.setTextSize(12.5f);
        tvLinkFeedback.setPadding(dp(10), dp(8), dp(10), dp(8));
        tvLinkFeedback.setVisibility(View.GONE);
        LinearLayout.LayoutParams fbLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        fbLp.topMargin = dp(8);
        tvLinkFeedback.setLayoutParams(fbLp);
        qrCard.addView(tvLinkFeedback);
        p.addView(qrCard);

        // Wi-Fi Card
        LinearLayout wifiCard = makeCard();
        tvLinkWifiTitle = makeSectionLabel(wifiCard);
        tvLinkWifiIp = new TextView(this);
        tvLinkWifiIp.setTextColor(Color.parseColor("#E2E8F0"));
        tvLinkWifiIp.setTextSize(12.5f);
        tvLinkWifiIp.setTypeface(Typeface.MONOSPACE);
        LinearLayout.LayoutParams wiLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        wiLp.topMargin = dp(6);
        tvLinkWifiIp.setLayoutParams(wiLp);
        wifiCard.addView(tvLinkWifiIp);

        etPcIp = new EditText(this);
        etPcIp.setTextColor(Color.WHITE);
        etPcIp.setHintTextColor(Color.parseColor("#64748B"));
        etPcIp.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        etPcIp.setBackgroundResource(R.drawable.bg_badge_neutral);
        etPcIp.setPadding(dp(12), dp(10), dp(12), dp(10));
        LinearLayout.LayoutParams etLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        etLp.topMargin = dp(10);
        etPcIp.setLayoutParams(etLp);
        wifiCard.addView(etPcIp);

        btnConnectPcIp = new Button(this);
        btnConnectPcIp.setAllCaps(false);
        btnConnectPcIp.setTextSize(13);
        btnConnectPcIp.setTypeface(null, Typeface.BOLD);
        btnConnectPcIp.setTextColor(Color.parseColor("#38BDF8"));
        btnConnectPcIp.setBackgroundResource(R.drawable.bg_btn_secondary);
        LinearLayout.LayoutParams cpLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(42));
        cpLp.topMargin = dp(8);
        btnConnectPcIp.setLayoutParams(cpLp);
        btnConnectPcIp.setOnClickListener(v -> {
            String ip = etPcIp.getText().toString().trim();
            if (!ip.isEmpty()) {
                transportHub.connectReverseToPc(ip, TransportHub.QR_REVERSE_PORT, null);
            }
        });
        wifiCard.addView(btnConnectPcIp);
        p.addView(wifiCard);

        // Bluetooth Card
        LinearLayout btCard = makeCard();
        tvLinkBtTitle = makeSectionLabel(btCard);
        tvLinkBtStatus = new TextView(this);
        tvLinkBtStatus.setTextSize(13);
        tvLinkBtStatus.setTypeface(null, Typeface.BOLD);
        tvLinkBtStatus.setPadding(dp(10), dp(8), dp(10), dp(8));
        LinearLayout.LayoutParams bsLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        bsLp.topMargin = dp(8);
        tvLinkBtStatus.setLayoutParams(bsLp);
        btCard.addView(tvLinkBtStatus);

        tvLinkBtHint = new TextView(this);
        tvLinkBtHint.setTextColor(Color.parseColor("#94A3B8"));
        tvLinkBtHint.setTextSize(12);
        LinearLayout.LayoutParams bhLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        bhLp.topMargin = dp(6);
        tvLinkBtHint.setLayoutParams(bhLp);
        btCard.addView(tvLinkBtHint);

        btnEnableBt = new Button(this);
        btnEnableBt.setAllCaps(false);
        btnEnableBt.setTextSize(13);
        btnEnableBt.setTypeface(null, Typeface.BOLD);
        btnEnableBt.setTextColor(Color.WHITE);
        btnEnableBt.setBackgroundResource(R.drawable.bg_btn_primary);
        LinearLayout.LayoutParams ebLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(42));
        ebLp.topMargin = dp(10);
        btnEnableBt.setLayoutParams(ebLp);
        btnEnableBt.setOnClickListener(v -> requestBluetoothAndStart());
        btCard.addView(btnEnableBt);
        p.addView(btCard);

        // v3.0 Background Keep-Alive, Vibration & GitHub Update Card
        LinearLayout sysCard = makeCard();
        tvFgsTitle = makeSectionLabel(sysCard);

        btnToggleFgs = new Button(this);
        btnToggleFgs.setAllCaps(false);
        btnToggleFgs.setTextSize(13);
        btnToggleFgs.setTypeface(null, Typeface.BOLD);
        btnToggleFgs.setTextColor(Color.WHITE);
        btnToggleFgs.setBackgroundResource(R.drawable.bg_btn_secondary);
        LinearLayout.LayoutParams fgsLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(42));
        fgsLp.topMargin = dp(8);
        btnToggleFgs.setLayoutParams(fgsLp);
        btnToggleFgs.setOnClickListener(v -> toggleForegroundService());
        sysCard.addView(btnToggleFgs);

        btnToggleVib = new Button(this);
        btnToggleVib.setAllCaps(false);
        btnToggleVib.setTextSize(12.5f);
        btnToggleVib.setTextColor(Color.parseColor("#86EFAC"));
        btnToggleVib.setBackgroundResource(R.drawable.bg_btn_secondary);
        LinearLayout.LayoutParams vbLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(40));
        vbLp.topMargin = dp(8);
        btnToggleVib.setLayoutParams(vbLp);
        btnToggleVib.setOnClickListener(v -> {
            vibOnDropEnabled = !vibOnDropEnabled;
            applyStrings();
        });
        sysCard.addView(btnToggleVib);

        btnCheckUpdate = new Button(this);
        btnCheckUpdate.setAllCaps(false);
        btnCheckUpdate.setTextSize(12.5f);
        btnCheckUpdate.setTextColor(Color.parseColor("#38BDF8"));
        btnCheckUpdate.setBackgroundResource(R.drawable.bg_btn_secondary);
        LinearLayout.LayoutParams cuLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(40));
        cuLp.topMargin = dp(8);
        btnCheckUpdate.setLayoutParams(cuLp);
        btnCheckUpdate.setOnClickListener(v -> runUpdateCheck());
        sysCard.addView(btnCheckUpdate);

        tvUpdateStatus = new TextView(this);
        tvUpdateStatus.setTextSize(12);
        tvUpdateStatus.setTextColor(Color.parseColor("#CBD5E1"));
        tvUpdateStatus.setVisibility(View.GONE);
        LinearLayout.LayoutParams usLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        usLp.topMargin = dp(6);
        tvUpdateStatus.setLayoutParams(usLp);
        sysCard.addView(tvUpdateStatus);

        btnOpenUpdate = new Button(this);
        btnOpenUpdate.setAllCaps(false);
        btnOpenUpdate.setTextSize(13);
        btnOpenUpdate.setTextColor(Color.WHITE);
        btnOpenUpdate.setBackgroundResource(R.drawable.bg_btn_primary);
        btnOpenUpdate.setVisibility(View.GONE);
        LinearLayout.LayoutParams ouLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(40));
        ouLp.topMargin = dp(6);
        btnOpenUpdate.setLayoutParams(ouLp);
        btnOpenUpdate.setOnClickListener(v -> {
            if (!latestUpdateUrl.isEmpty()) {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(latestUpdateUrl)));
            }
        });
        sysCard.addView(btnOpenUpdate);
        p.addView(sysCard);

        return p;
    }

    private Button makeSmallStressBtn(LinearLayout row, final int seconds, boolean first) {
        Button b = new Button(this);
        b.setAllCaps(false);
        b.setTextSize(12);
        b.setTextColor(Color.parseColor("#E2E8F0"));
        b.setBackgroundResource(R.drawable.bg_btn_secondary);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(36), 1f);
        if (!first) lp.leftMargin = dp(5);
        b.setLayoutParams(lp);
        b.setOnClickListener(v -> {
            powerMonitor.startStressTest(seconds);
            updatePowerAndUsbUi();
        });
        row.addView(b);
        return b;
    }

    private void toggleForegroundService() {
        Intent svc = new Intent(this, LinkForegroundService.class);
        if (LinkForegroundService.isRunning()) {
            svc.setAction(LinkForegroundService.ACTION_STOP);
            startService(svc);
        } else {
            if (Build.VERSION.SDK_INT >= 33 &&
                    checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIF_PERM);
            }
            if (Build.VERSION.SDK_INT >= 26) {
                startForegroundService(svc);
            } else {
                startService(svc);
            }
        }
        uiHandler.postDelayed(this::updateLinkTabUi, 250);
    }

    private void runUpdateCheck() {
        tvUpdateStatus.setVisibility(View.VISIBLE);
        tvUpdateStatus.setTextColor(Color.parseColor("#94A3B8"));
        tvUpdateStatus.setText(AppStrings.t("upd_checking"));
        btnOpenUpdate.setVisibility(View.GONE);
        UpdateChecker.checkAsync((ok, avail, latest, url) -> {
            if (!ok) {
                tvUpdateStatus.setTextColor(Color.parseColor("#F59E0B"));
                tvUpdateStatus.setText(AppStrings.t("upd_failed"));
            } else if (avail) {
                latestUpdateUrl = url;
                tvUpdateStatus.setTextColor(Color.parseColor("#86EFAC"));
                tvUpdateStatus.setText(String.format(Locale.ROOT, AppStrings.t("upd_available"), latest));
                btnOpenUpdate.setText(AppStrings.t("upd_open_download"));
                btnOpenUpdate.setVisibility(View.VISIBLE);
            } else {
                tvUpdateStatus.setTextColor(Color.parseColor("#38BDF8"));
                tvUpdateStatus.setText(AppStrings.t("upd_up_to_date"));
            }
        });
    }

    private LinearLayout buildOtgPanel() {
        LinearLayout p = new LinearLayout(this);
        p.setOrientation(LinearLayout.VERTICAL);

        LinearLayout headerCard = makeCard();
        tvOtgTitle = makeSectionLabel(headerCard);
        tvOtgSupportBadge = new TextView(this);
        tvOtgSupportBadge.setTextSize(13);
        tvOtgSupportBadge.setTypeface(null, Typeface.BOLD);
        tvOtgSupportBadge.setPadding(dp(12), dp(8), dp(12), dp(8));
        LinearLayout.LayoutParams sbLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sbLp.topMargin = dp(8);
        tvOtgSupportBadge.setLayoutParams(sbLp);
        headerCard.addView(tvOtgSupportBadge);

        tvOtgHint = new TextView(this);
        tvOtgHint.setTextColor(Color.parseColor("#94A3B8"));
        tvOtgHint.setTextSize(12.5f);
        LinearLayout.LayoutParams hLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hLp.topMargin = dp(8);
        tvOtgHint.setLayoutParams(hLp);
        headerCard.addView(tvOtgHint);
        p.addView(headerCard);

        LinearLayout vbusCard = makeCard();
        tvOtgVbusTitle = makeSectionLabel(vbusCard);
        tvOtgVbusInfo = new TextView(this);
        tvOtgVbusInfo.setTextColor(Color.parseColor("#E2E8F0"));
        tvOtgVbusInfo.setTextSize(12.5f);
        tvOtgVbusInfo.setTypeface(Typeface.MONOSPACE);
        LinearLayout.LayoutParams viLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        viLp.topMargin = dp(6);
        tvOtgVbusInfo.setLayoutParams(viLp);
        vbusCard.addView(tvOtgVbusInfo);

        tvOtgVbusStatus = new TextView(this);
        tvOtgVbusStatus.setTextSize(12);
        LinearLayout.LayoutParams vsLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        vsLp.topMargin = dp(4);
        tvOtgVbusStatus.setLayoutParams(vsLp);
        vbusCard.addView(tvOtgVbusStatus);

        btnOtgBaseline = new Button(this);
        btnOtgBaseline.setAllCaps(false);
        btnOtgBaseline.setTextSize(12.5f);
        btnOtgBaseline.setTextColor(Color.parseColor("#E2E8F0"));
        btnOtgBaseline.setBackgroundResource(R.drawable.bg_btn_secondary);
        LinearLayout.LayoutParams blLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(40));
        blLp.topMargin = dp(8);
        btnOtgBaseline.setLayoutParams(blLp);
        btnOtgBaseline.setOnClickListener(v -> {
            otgBaselineMa = Math.abs(powerMonitor.readSnapshot().currentMa);
            hasOtgBaseline = true;
            updateOtgVbusUi();
        });
        vbusCard.addView(btnOtgBaseline);
        p.addView(vbusCard);

        LinearLayout devCard = makeCard();
        tvOtgDevicesTitle = makeSectionLabel(devCard);
        otgDevicesContainer = new LinearLayout(this);
        otgDevicesContainer.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams dcLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        dcLp.topMargin = dp(6);
        otgDevicesContainer.setLayoutParams(dcLp);
        devCard.addView(otgDevicesContainer);

        btnOtgProbe = new Button(this);
        btnOtgProbe.setAllCaps(false);
        btnOtgProbe.setTextSize(13.5f);
        btnOtgProbe.setTypeface(null, Typeface.BOLD);
        btnOtgProbe.setTextColor(Color.WHITE);
        btnOtgProbe.setBackgroundResource(R.drawable.bg_btn_primary);
        LinearLayout.LayoutParams prLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(44));
        prLp.topMargin = dp(10);
        btnOtgProbe.setLayoutParams(prLp);
        btnOtgProbe.setOnClickListener(v -> otgTester.probeFirstDevice());
        devCard.addView(btnOtgProbe);

        btnOtgRefresh = new Button(this);
        btnOtgRefresh.setAllCaps(false);
        btnOtgRefresh.setTextSize(13);
        btnOtgRefresh.setTextColor(Color.parseColor("#CBD5E1"));
        btnOtgRefresh.setBackgroundResource(R.drawable.bg_btn_secondary);
        LinearLayout.LayoutParams rfLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(40));
        rfLp.topMargin = dp(8);
        btnOtgRefresh.setLayoutParams(rfLp);
        btnOtgRefresh.setOnClickListener(v -> refreshOtgList());
        devCard.addView(btnOtgRefresh);

        tvOtgProbeResult = new TextView(this);
        tvOtgProbeResult.setTextSize(13);
        tvOtgProbeResult.setPadding(dp(12), dp(8), dp(12), dp(8));
        tvOtgProbeResult.setVisibility(View.GONE);
        LinearLayout.LayoutParams resLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        resLp.topMargin = dp(10);
        tvOtgProbeResult.setLayoutParams(resLp);
        devCard.addView(tvOtgProbeResult);

        p.addView(devCard);
        return p;
    }

    private void requestBluetoothAndStart() {
        if (Build.VERSION.SDK_INT >= 31) {
            boolean needConn = checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED;
            boolean needScan = checkSelfPermission(Manifest.permission.BLUETOOTH_SCAN) != PackageManager.PERMISSION_GRANTED;
            if (needConn || needScan) {
                requestPermissions(new String[]{
                        Manifest.permission.BLUETOOTH_CONNECT,
                        Manifest.permission.BLUETOOTH_SCAN
                }, REQ_BT_PERMS);
                return;
            }
        }
        transportHub.startBluetoothServerIfPermitted();
        updateLinkTabUi();
    }

    private LinearLayout makeRow() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(8);
        row.setLayoutParams(lp);
        return row;
    }

    private TextView[] makeMetricCard(LinearLayout row, String accentHex, boolean left) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackgroundResource(R.drawable.bg_card);
        card.setPadding(dp(12), dp(9), dp(12), dp(9));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        if (left) lp.rightMargin = dp(4); else lp.leftMargin = dp(4);
        card.setLayoutParams(lp);

        TextView label = new TextView(this);
        label.setTextColor(Color.parseColor("#94A3B8"));
        label.setTextSize(11);

        TextView value = new TextView(this);
        value.setTextColor(Color.parseColor(accentHex));
        value.setTextSize(19);
        value.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        value.setText("--");

        card.addView(label);
        card.addView(value);
        row.addView(card);
        return new TextView[]{label, value};
    }

    private TextView makePinChip(LinearLayout row, boolean first) {
        TextView tv = new TextView(this);
        tv.setTextSize(10.5f);
        tv.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        tv.setGravity(Gravity.CENTER);
        tv.setPadding(dp(4), dp(7), dp(4), dp(7));
        tv.setBackgroundResource(R.drawable.bg_badge_neutral);
        tv.setTextColor(Color.parseColor("#CBD5E1"));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        if (!first) lp.leftMargin = dp(5);
        tv.setLayoutParams(lp);
        row.addView(tv);
        return tv;
    }

    private LinearLayout makeCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackgroundResource(R.drawable.bg_card);
        card.setPadding(dp(14), dp(11), dp(14), dp(11));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(10);
        card.setLayoutParams(lp);
        return card;
    }

    private TextView makeSectionLabel(LinearLayout parent) {
        TextView tv = new TextView(this);
        tv.setTextColor(Color.parseColor("#94A3B8"));
        tv.setTextSize(12);
        tv.setTypeface(null, Typeface.BOLD);
        parent.addView(tv);
        return tv;
    }

    private void switchTab(int index) {
        activeTab = index;
        panelPower.setVisibility(index == 0 ? View.VISIBLE : View.GONE);
        panelLink.setVisibility(index == 1 ? View.VISIBLE : View.GONE);
        panelOtg.setVisibility(index == 2 ? View.VISIBLE : View.GONE);
        updateTabStyles();
        if (index == 1) updateLinkTabUi();
        if (index == 2) refreshOtgList();
    }

    private void updateTabStyles() {
        Button[] all = new Button[]{btnTabPower, btnTabLink, btnTabOtg};
        for (int i = 0; i < all.length; i++) {
            all[i].setBackgroundResource(activeTab == i ? R.drawable.bg_btn_primary : R.drawable.bg_btn_secondary);
            all[i].setTextColor(Color.parseColor(activeTab == i ? "#FFFFFF" : "#94A3B8"));
        }
    }

    private void applyStrings() {
        tvTitle.setText(AppStrings.t("app_title"));
        btnLang.setText(AppStrings.LANG_UK.equals(AppStrings.getLang()) ? "UA | en" : "ua | EN");
        btnTabPower.setText(AppStrings.t("tab_power"));
        btnTabLink.setText(AppStrings.t("tab_link"));
        btnTabOtg.setText(AppStrings.t("tab_otg"));

        lblCurrent.setText(AppStrings.t("metric_current"));
        lblVoltage.setText(AppStrings.t("metric_voltage"));
        lblPower.setText(AppStrings.t("metric_power"));
        lblTemp.setText(AppStrings.t("metric_temp"));
        lblBattery.setText(AppStrings.t("metric_battery"));
        lblPlug.setText(AppStrings.t("metric_plug"));
        tvUsbCtrlTitle.setText(AppStrings.t("usb_ctrl_title"));
        tvAnalyzerTitle.setText(AppStrings.t("analyzer_title"));
        btnAnalyzerReset.setText(AppStrings.t("analyzer_reset"));
        tvStressTitle.setText(AppStrings.t("stress_title"));
        btnStress1m.setText(AppStrings.t("stress_btn_1m"));
        btnStress3m.setText(AppStrings.t("stress_btn_3m"));
        btnStress5m.setText(AppStrings.t("stress_btn_5m"));
        btnStressStop.setText(AppStrings.t("stress_btn_stop"));
        btnPortInspector.setText(AppStrings.t("btn_port_inspector"));
        tvFgsTitle.setText(AppStrings.t("fgs_title"));
        btnToggleVib.setText(AppStrings.t(vibOnDropEnabled ? "vib_toggle_on" : "vib_toggle_off"));
        btnToggleVib.setTextColor(Color.parseColor(vibOnDropEnabled ? "#86EFAC" : "#94A3B8"));
        btnCheckUpdate.setText(AppStrings.t("btn_check_update"));
        btnOpenUpdate.setText(AppStrings.t("upd_open_download"));
        tvChartTitle.setText(AppStrings.t("chart_title"));
        tvVerdictSection.setText(AppStrings.t("verdict_section"));
        tvDeviceTitle.setText(AppStrings.t("device_info_title"));

        // PC Link tab
        tvLinkQrTitle.setText(AppStrings.t("link_qr_title"));
        tvLinkQrDesc.setText(AppStrings.t("link_qr_desc"));
        btnScanQr.setText(AppStrings.t("link_scan_qr_btn"));
        tvLinkWifiTitle.setText(AppStrings.t("link_wifi_title"));
        etPcIp.setHint(AppStrings.t("link_manual_hint"));
        btnConnectPcIp.setText(AppStrings.t("link_connect_pc_btn"));
        tvLinkBtTitle.setText(AppStrings.t("link_bt_title"));
        tvLinkBtHint.setText(AppStrings.t("link_bt_hint"));
        btnEnableBt.setText(AppStrings.t("link_bt_enable_btn"));

        // OTG tab
        tvOtgTitle.setText(AppStrings.t("otg_title"));
        boolean sup = otgTester.isHostSupported();
        tvOtgSupportBadge.setText(AppStrings.t(sup ? "otg_supported" : "otg_unsupported"));
        tvOtgSupportBadge.setBackgroundResource(sup ? R.drawable.bg_badge_ok : R.drawable.bg_badge_fail);
        tvOtgSupportBadge.setTextColor(Color.parseColor(sup ? "#86EFAC" : "#FCA5A5"));
        tvOtgHint.setText(AppStrings.t("otg_hint"));
        tvOtgVbusTitle.setText(AppStrings.t("otg_vbus_title"));
        tvOtgDevicesTitle.setText(AppStrings.t("otg_devices_title"));
        btnOtgProbe.setText(AppStrings.t("otg_probe_btn"));
        btnOtgRefresh.setText(AppStrings.t("otg_refresh_btn"));
        btnOtgBaseline.setText(AppStrings.t("otg_baseline_btn"));

        updateConnectionBadge();
        updateVerdictUi();
        chartView.invalidate();
    }

    private void updateConnectionBadge() {
        if (!pcConnected) {
            tvConnBadge.setText("○ " + AppStrings.t("pc_standalone"));
            tvConnBadge.setBackgroundResource(R.drawable.bg_badge_neutral);
            tvConnBadge.setTextColor(Color.parseColor("#CBD5E1"));
        } else if (TransportHub.TRANSPORT_WIFI.equals(pcTransport)) {
            tvConnBadge.setText("● " + AppStrings.t("pc_wifi"));
            tvConnBadge.setBackgroundResource(R.drawable.bg_badge_accent);
            tvConnBadge.setTextColor(Color.parseColor("#7DD3FC"));
        } else if (TransportHub.TRANSPORT_BLUETOOTH.equals(pcTransport)) {
            tvConnBadge.setText("● " + AppStrings.t("pc_bt"));
            tvConnBadge.setBackgroundResource(R.drawable.bg_badge_accent);
            tvConnBadge.setTextColor(Color.parseColor("#C4B5FD"));
        } else {
            tvConnBadge.setText("● " + AppStrings.t("pc_usb_adb"));
            tvConnBadge.setBackgroundResource(R.drawable.bg_badge_ok);
            tvConnBadge.setTextColor(Color.parseColor("#86EFAC"));
        }
    }

    private void updatePowerAndUsbUi() {
        PowerMonitor.Snapshot s = powerMonitor.readSnapshot();
        UsbStateMonitor.State us = usbStateMonitor.getState();

        valCurrent.setText(String.format(Locale.ROOT, "%+d %s", s.currentMa, AppStrings.t("unit_ma")));
        valVoltage.setText(String.format(Locale.ROOT, "%d %s", s.voltageMv, AppStrings.t("unit_mv")));
        valPower.setText(String.format(Locale.ROOT, "%.2f %s", s.powerW, AppStrings.t("unit_w")));
        valTemp.setText(String.format(Locale.ROOT, "%.1f °C", s.tempC));
        valBattery.setText(String.format(Locale.ROOT, "%d%%", s.levelPct));
        valPlug.setText(AppStrings.t("plug_" + s.plugKey));
        valCurrent.setTextColor(Color.parseColor(s.currentMa > 0 ? "#22C55E" : s.currentMa < 0 ? "#38BDF8" : "#94A3B8"));

        // Live USB controller pin chips
        setChip(chipVbus, AppStrings.t("pin_vbus") + "\n" + AppStrings.t(s.plugged ? "state_on" : "state_off"),
                s.plugged ? "OK" : "NEUTRAL");
        setChip(chipUsbState, AppStrings.t("pin_state") + "\n" + AppStrings.t(us.connected ? "state_on" : "state_off"),
                us.connected ? "OK" : (s.plugged ? "WARN" : "NEUTRAL"));
        setChip(chipUsbConf, AppStrings.t("pin_data") + "\n" + AppStrings.t(us.configured ? "state_on" : "state_off"),
                us.configured ? "OK" : (us.connected ? "FAIL" : "NEUTRAL"));
        setChip(chipFlaps, AppStrings.t("pin_flaps") + "\n" + us.flapCount,
                us.flapCount >= 2 ? "FAIL" : (us.flapCount == 1 ? "WARN" : "OK"));

        if (us.flapCount > lastObservedFlaps && vibOnDropEnabled) {
            TransportHub.vibrateDevice(this, 120);
        }
        lastObservedFlaps = us.flapCount;

        tvAnalyzerStats.setText(String.format(Locale.ROOT, AppStrings.t("analyzer_stats"),
                AppStrings.t(s.chargerProfileKey), s.minChargeMa, s.meanChargeMa, s.maxChargeMa,
                s.stabilityPct, s.dipCount)
                + String.format(Locale.ROOT, "\n%s | %s: %d mV | %s: %+.2f °C/min",
                AppStrings.t(s.chargingProtocolKey),
                AppStrings.t("metric_sag"), s.voltageSagMv,
                AppStrings.t("metric_temp_trend"), s.tempDeltaPerMin));

        if (s.stressActive) {
            tvStressStatus.setTextColor(Color.parseColor("#38BDF8"));
            tvStressStatus.setText(String.format(Locale.ROOT, AppStrings.t("stress_status_run"),
                    s.stressRemainingSec, s.stressTempDeltaC, s.peakWatts, s.voltageSagMv));
        } else {
            tvStressStatus.setTextColor(Color.parseColor("#94A3B8"));
            tvStressStatus.setText(AppStrings.t("stress_status_idle"));
        }

        chartView.addSample(s.currentMa, s.voltageMv);

        String details = String.format(Locale.ROOT,
                "%s: %s %s | %s: %s (API %d)\n%s: %s | USB funcs: %s | %s: %d",
                AppStrings.t("model_label"), Build.MANUFACTURER, Build.MODEL,
                AppStrings.t("android_label"), Build.VERSION.RELEASE, Build.VERSION.SDK_INT,
                AppStrings.t("otg_support_label"), AppStrings.t(otgTester.isHostSupported() ? "yes" : "no"),
                us.functions.isEmpty() ? "—" : us.functions,
                AppStrings.t("raw_current_label"), s.rawCurrent);
        tvDeviceDetails.setText(details);

        if (!hasSyncedVerdict) updateVerdictUi();
    }

    private void setChip(TextView tv, String text, String level) {
        tv.setText(text);
        if ("OK".equals(level)) {
            tv.setBackgroundResource(R.drawable.bg_badge_ok);
            tv.setTextColor(Color.parseColor("#86EFAC"));
        } else if ("FAIL".equals(level)) {
            tv.setBackgroundResource(R.drawable.bg_badge_fail);
            tv.setTextColor(Color.parseColor("#FCA5A5"));
        } else if ("WARN".equals(level)) {
            tv.setBackgroundResource(R.drawable.bg_badge_warn);
            tv.setTextColor(Color.parseColor("#FDE68A"));
        } else {
            tv.setBackgroundResource(R.drawable.bg_badge_neutral);
            tv.setTextColor(Color.parseColor("#94A3B8"));
        }
    }

    private void updateLinkTabUi() {
        String ip = TransportHub.getLocalWifiIp();
        if (ip.isEmpty()) {
            tvLinkWifiIp.setText(AppStrings.t("link_wifi_no_ip"));
        } else {
            tvLinkWifiIp.setText(String.format(Locale.ROOT, AppStrings.t("link_wifi_ip"), ip));
        }

        boolean btOn = transportHub.isBluetoothServerActive();
        tvLinkBtStatus.setText(AppStrings.t(btOn ? "link_bt_on" : "link_bt_off"));
        tvLinkBtStatus.setBackgroundResource(btOn ? R.drawable.bg_badge_ok : R.drawable.bg_badge_warn);
        tvLinkBtStatus.setTextColor(Color.parseColor(btOn ? "#86EFAC" : "#FDE68A"));

        boolean fgsOn = LinkForegroundService.isRunning();
        btnToggleFgs.setText(AppStrings.t(fgsOn ? "fgs_toggle_on" : "fgs_toggle_off"));
        btnToggleFgs.setBackgroundResource(fgsOn ? R.drawable.bg_badge_ok : R.drawable.bg_btn_secondary);
        btnToggleFgs.setTextColor(Color.parseColor(fgsOn ? "#86EFAC" : "#FFFFFF"));
    }

    private void updateVerdictUi() {
        if (hasSyncedVerdict) {
            boolean isEn = AppStrings.LANG_EN.equals(AppStrings.getLang());
            tvVerdictTitle.setText("[" + verdictLevel + "] " + (isEn ? verdictTitleEn : verdictTitleUk));
            tvVerdictDesc.setText(isEn ? verdictSummaryEn : verdictSummaryUk);
            if ("OK".equals(verdictLevel)) {
                cardVerdict.setBackgroundResource(R.drawable.bg_badge_ok);
                tvVerdictTitle.setTextColor(Color.parseColor("#86EFAC"));
            } else if ("FAIL".equals(verdictLevel)) {
                cardVerdict.setBackgroundResource(R.drawable.bg_badge_fail);
                tvVerdictTitle.setTextColor(Color.parseColor("#FCA5A5"));
            } else {
                cardVerdict.setBackgroundResource(R.drawable.bg_badge_warn);
                tvVerdictTitle.setTextColor(Color.parseColor("#FDE68A"));
            }
            StringBuilder sb = new StringBuilder();
            if (!verdictLinkSpeed.isEmpty()) sb.append(AppStrings.t("verdict_link_label")).append(": ").append(verdictLinkSpeed);
            if (verdictWriteMbps > 0 || verdictReadMbps > 0) {
                if (sb.length() > 0) sb.append(" | ");
                sb.append(String.format(Locale.ROOT, "%s: %.1f MB/s  %s: %.1f MB/s",
                        AppStrings.t("verdict_write_label"), verdictWriteMbps,
                        AppStrings.t("verdict_read_label"), verdictReadMbps));
            }
            tvVerdictMetrics.setText(sb.toString());
            tvVerdictMetrics.setVisibility(sb.length() > 0 ? View.VISIBLE : View.GONE);
        } else {
            cardVerdict.setBackgroundResource(R.drawable.bg_card);
            tvVerdictTitle.setTextColor(Color.parseColor(pcConnected ? "#38BDF8" : "#F8FAFC"));
            tvVerdictTitle.setText(AppStrings.t(pcConnected ? "verdict_pc_ready_title" : "verdict_idle_title"));
            tvVerdictDesc.setText(pcConnected
                    ? String.format(Locale.ROOT, AppStrings.t("verdict_pc_ready_desc"), pcTransport)
                    : AppStrings.t("verdict_idle_desc"));
            tvVerdictMetrics.setVisibility(View.GONE);
        }

        if (activeTestKey != null && !activeTestKey.isEmpty()) {
            tvActiveTest.setText(AppStrings.t(activeTestKey) + (activeTestPct >= 0 ? " (" + activeTestPct + "%)" : ""));
            tvActiveTest.setVisibility(View.VISIBLE);
            progressActiveTest.setProgress(Math.max(0, activeTestPct));
            progressActiveTest.setVisibility(activeTestPct >= 0 ? View.VISIBLE : View.GONE);
        } else {
            tvActiveTest.setVisibility(View.GONE);
            progressActiveTest.setVisibility(View.GONE);
        }
    }

    private void updateOtgVbusUi() {
        PowerMonitor.Snapshot s = powerMonitor.readSnapshot();
        int curDraw = Math.abs(s.currentMa);
        String baseStr = hasOtgBaseline ? (otgBaselineMa + " " + AppStrings.t("unit_ma")) : "--";
        tvOtgVbusInfo.setText(String.format(Locale.ROOT, "%s: %s | %s: %d %s",
                AppStrings.t("otg_baseline"), baseStr,
                AppStrings.t("otg_current_draw"), curDraw, AppStrings.t("unit_ma")));
        boolean active = otgTester.getDeviceCount() > 0 || (hasOtgBaseline && (curDraw - otgBaselineMa) > 60 && !s.plugged);
        tvOtgVbusStatus.setText(AppStrings.t(active ? "otg_vbus_active" : "otg_vbus_idle"));
        tvOtgVbusStatus.setTextColor(Color.parseColor(active ? "#86EFAC" : "#94A3B8"));
    }

    private void refreshOtgList() {
        if (otgDevicesContainer == null) return;
        otgDevicesContainer.removeAllViews();
        List<OtgTester.DeviceInfo> devices = otgTester.listDevices();
        if (devices.isEmpty()) {
            TextView empty = new TextView(this);
            empty.setText(AppStrings.t("otg_no_devices"));
            empty.setTextColor(Color.parseColor("#94A3B8"));
            empty.setTextSize(13);
            otgDevicesContainer.addView(empty);
            return;
        }
        for (OtgTester.DeviceInfo d : devices) {
            LinearLayout item = new LinearLayout(this);
            item.setOrientation(LinearLayout.VERTICAL);
            item.setBackgroundResource(d.isPhone ? R.drawable.bg_badge_ok : R.drawable.bg_badge_neutral);
            item.setPadding(dp(12), dp(10), dp(12), dp(10));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            lp.bottomMargin = dp(8);
            item.setLayoutParams(lp);

            if (d.isPhone) {
                TextView pBanner = new TextView(this);
                pBanner.setText(String.format(Locale.ROOT, AppStrings.t("otg_phone_detected"), d.phoneBrand));
                pBanner.setTextColor(Color.parseColor("#86EFAC"));
                pBanner.setTextSize(12);
                pBanner.setTypeface(null, Typeface.BOLD);
                item.addView(pBanner);
            }

            TextView name = new TextView(this);
            name.setText(d.name);
            name.setTextColor(Color.parseColor("#F8FAFC"));
            name.setTextSize(14);
            name.setTypeface(null, Typeface.BOLD);
            item.addView(name);

            TextView meta = new TextView(this);
            String mfgPart = d.manufacturer.isEmpty() ? "" : (d.manufacturer + " | ");
            meta.setText(String.format(Locale.ROOT, "%sVID:PID %04X:%04X\n%s\n%s: %d | %s: %d",
                    mfgPart, d.vid, d.pid, AppStrings.t(d.classKey),
                    AppStrings.t("otg_interfaces"), d.interfaceCount,
                    AppStrings.t("otg_endpoints"), d.endpointCount));
            meta.setTextColor(Color.parseColor("#CBD5E1"));
            meta.setTextSize(12);
            meta.setTypeface(Typeface.MONOSPACE);
            item.addView(meta);
            otgDevicesContainer.addView(item);
        }
    }

    // TransportHub.Listener callbacks
    @Override
    public void onConnectionChanged(boolean connected, String transport) {
        this.pcConnected = connected;
        this.pcTransport = transport;
        updateConnectionBadge();
        updateVerdictUi();
    }

    @Override
    public void onBluetoothServerStateChanged(boolean active) {
        updateLinkTabUi();
    }

    @Override
    public void onLinkFeedback(String level, String message) {
        tvLinkFeedback.setText(message);
        tvLinkFeedback.setVisibility(View.VISIBLE);
        if ("OK".equals(level)) {
            tvLinkFeedback.setBackgroundResource(R.drawable.bg_badge_ok);
            tvLinkFeedback.setTextColor(Color.parseColor("#86EFAC"));
        } else if ("FAIL".equals(level)) {
            tvLinkFeedback.setBackgroundResource(R.drawable.bg_badge_fail);
            tvLinkFeedback.setTextColor(Color.parseColor("#FCA5A5"));
        } else {
            tvLinkFeedback.setBackgroundResource(R.drawable.bg_badge_accent);
            tvLinkFeedback.setTextColor(Color.parseColor("#7DD3FC"));
        }
    }

    @Override
    public void onActiveTestStatus(String statusKey, int progressPct) {
        this.activeTestKey = statusKey;
        this.activeTestPct = progressPct;
        updateVerdictUi();
    }

    @Override
    public void onVerdictSynced(String level, String titleUk, String titleEn,
                                String summaryUk, String summaryEn,
                                String linkSpeed, double writeMbps, double readMbps) {
        this.hasSyncedVerdict = true;
        this.verdictLevel = level;
        this.verdictTitleUk = titleUk;
        this.verdictTitleEn = titleEn;
        this.verdictSummaryUk = summaryUk;
        this.verdictSummaryEn = summaryEn;
        this.verdictLinkSpeed = linkSpeed;
        this.verdictWriteMbps = writeMbps;
        this.verdictReadMbps = readMbps;
        updateVerdictUi();
    }

    @Override
    public void onLanguageChanged(String lang) {
        AppStrings.setLang(this, lang);
        applyStrings();
        updatePowerAndUsbUi();
        updateLinkTabUi();
        refreshOtgList();
    }

    // OtgTester.Listener
    @Override
    public void onDevicesChanged() {
        uiHandler.post(() -> {
            refreshOtgList();
            updateOtgVbusUi();
        });
    }

    @Override
    public void onProbeResult(String level, String message) {
        uiHandler.post(() -> {
            tvOtgProbeResult.setText(message);
            tvOtgProbeResult.setVisibility(View.VISIBLE);
            if ("OK".equals(level)) {
                tvOtgProbeResult.setBackgroundResource(R.drawable.bg_badge_ok);
                tvOtgProbeResult.setTextColor(Color.parseColor("#86EFAC"));
            } else if ("FAIL".equals(level)) {
                tvOtgProbeResult.setBackgroundResource(R.drawable.bg_badge_fail);
                tvOtgProbeResult.setTextColor(Color.parseColor("#FCA5A5"));
            } else if ("WARN".equals(level)) {
                tvOtgProbeResult.setBackgroundResource(R.drawable.bg_badge_warn);
                tvOtgProbeResult.setTextColor(Color.parseColor("#FDE68A"));
            } else {
                tvOtgProbeResult.setBackgroundResource(R.drawable.bg_badge_neutral);
                tvOtgProbeResult.setTextColor(Color.parseColor("#CBD5E1"));
            }
        });
    }
}
