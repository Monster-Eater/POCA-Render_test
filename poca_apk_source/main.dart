import 'dart:collection';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_inappwebview/flutter_inappwebview.dart';

const site = 'https://poca-render-test.onrender.com';
const channel = MethodChannel('pk.poca.nova/files');
bool trusted(Uri? url) => url != null && url.scheme == 'https' &&
    url.host == 'poca-render-test.onrender.com' && url.port == 443 &&
    url.userInfo.isEmpty;

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final script = await rootBundle.loadString('assets/export.js');
  runApp(MaterialApp(debugShowCheckedModeBanner: false, title: 'POCA-Nova Checklist',
    theme: ThemeData.dark(useMaterial3: true), home: Portal(script: script)));
}
class Portal extends StatefulWidget {
  const Portal({super.key, required this.script});
  final String script;
  @override State<Portal> createState() => _PortalState();
}
class _PortalState extends State<Portal> {
  InAppWebViewController? web;
  int progress = 0;
  bool failed = false;
  bool saving = false;
  void notice(String message) {
    if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
  }
  Future<bool> saveReport(List<dynamic> args) async {
    if (saving || args.length != 3 || !trusted(await web?.getUrl())) return false;
    final name = args[0]; final mime = args[1]; final encoded = args[2];
    if (name is! String || mime is! String || encoded is! String || encoded.length > 28000000) return false;
    const pdf = 'application/pdf';
    const xlsx = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
    if (mime != pdf && mime != xlsx) return false;
    final suffix = mime == pdf ? '.pdf' : '.xlsx';
    if (!name.toLowerCase().endsWith(suffix)) return false;
    final safeName = name.replaceAll(RegExp(r'[^a-zA-Z0-9._ -]'), '_');
    saving = true;
    try {
      final data = base64Decode(encoded);
      final saved = await channel.invokeMethod<bool>('save', {'name': safeName, 'mime': mime, 'bytes': data});
      if (saved == true) notice('Report saved');
      return saved == true;
    } catch (_) { notice('Could not save report'); return false; }
    finally { saving = false; }
  }
  Future<void> back() async {
    if (await web?.canGoBack() == true) { await web?.goBack(); }
    else { SystemNavigator.pop(); }
  }
  @override Widget build(BuildContext context) => PopScope(
    canPop: false,
    onPopInvokedWithResult: (didPop, result) { if (!didPop) back(); },
    child: Scaffold(backgroundColor: const Color(0xff101c30), body: SafeArea(child: Column(children: [
      if (progress < 100 && !failed) LinearProgressIndicator(value: progress == 0 ? null : progress / 100),
      Expanded(child: Stack(children: [
        InAppWebView(
          initialUrlRequest: URLRequest(url: WebUri(site)),
          initialUserScripts: UnmodifiableListView([UserScript(source: widget.script, injectionTime: UserScriptInjectionTime.AT_DOCUMENT_START, forMainFrameOnly: true)]),
          initialSettings: InAppWebViewSettings(javaScriptEnabled: true, useShouldOverrideUrlLoading: true,
            useOnDownloadStart: true, javaScriptCanOpenWindowsAutomatically: false,
            supportMultipleWindows: false, thirdPartyCookiesEnabled: false, allowFileAccess: false,
            allowFileAccessFromFileURLs: false, allowUniversalAccessFromFileURLs: false),
          onWebViewCreated: (c) { web = c; c.addJavaScriptHandler(handlerName: 'savePocaReport', callback: saveReport); },
          shouldOverrideUrlLoading: (c, action) async => trusted(action.request.url) ? NavigationActionPolicy.ALLOW : NavigationActionPolicy.CANCEL,
          onLoadStart: (c, url) { if (mounted) setState(() { failed = false; progress = 0; }); },
          onProgressChanged: (c, p) { if (mounted) setState(() => progress = p); },
          onReceivedError: (c, req, err) { if (req.isForMainFrame == true && mounted) setState(() => failed = true); },
          onDownloadStartRequest: (c, req) { notice('Download not supported by this link. Use the PDF or Excel export buttons.'); },
        ),
        if (failed) Positioned.fill(child: ColoredBox(color: const Color(0xff101c30), child: Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
          const Icon(Icons.cloud_off, size: 48), const SizedBox(height: 16), const Text('Unable to connect to POCA'),
          const Text('Check your internet connection.'), const SizedBox(height: 16), FilledButton(onPressed: () { setState(() {failed = false; progress = 0;}); web?.loadUrl(urlRequest: URLRequest(url: WebUri(site))); }, child: const Text('Retry')),
        ])))),
      ])),
    ]))));
}
