package pk.poca.poca_nova

import android.app.Activity
import android.content.Intent
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private var pending: MethodChannel.Result? = null
    private var report: ByteArray? = null
    private val requestSave = 741
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "pk.poca.nova/files").setMethodCallHandler { call, result ->
            if (call.method != "save") { result.notImplemented(); return@setMethodCallHandler }
            if (pending != null) { result.error("BUSY", "A file is already being saved", null); return@setMethodCallHandler }
            val bytes = call.argument<ByteArray>("bytes")
            val mime = call.argument<String>("mime")
            val name = call.argument<String>("name")
            if (bytes == null || bytes.size > 20000000 || name == null || mime !in setOf("application/pdf", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")) {
                result.error("INVALID", "Invalid file", null); return@setMethodCallHandler
            }
            pending = result; report = bytes
            try {
                val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE); type = mime; putExtra(Intent.EXTRA_TITLE, name)
                }
                startActivityForResult(intent, requestSave)
            } catch (e: Exception) { pending = null; report = null; result.error("SAVE", "File picker unavailable", null) }
        }
    }
    @Deprecated("Android activity result callback")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != requestSave) return
        val result = pending; val bytes = report; pending = null; report = null
        if (result == null) return
        val uri = data?.data
        if (resultCode != Activity.RESULT_OK || uri == null || bytes == null) { result.success(false); return }
        try {
            val stream = contentResolver.openOutputStream(uri) ?: throw IllegalStateException("Cannot open file")
            stream.use { it.write(bytes) }
            result.success(true)
        } catch (e: Exception) { result.error("WRITE", "Unable to save report", null) }
    }
}
