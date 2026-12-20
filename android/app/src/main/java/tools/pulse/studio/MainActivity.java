package tools.pulse.studio;

import android.app.Activity;
import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.*;
import android.util.Base64;
import android.webkit.*;
import android.view.*;
import android.graphics.Color;
import com.chaquo.python.*;
import com.chaquo.python.android.AndroidPlatform;
import org.bouncycastle.crypto.signers.Ed25519Signer;
import org.bouncycastle.crypto.params.Ed25519PublicKeyParameters;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.*;
import javax.net.ssl.HttpsURLConnection;

public final class MainActivity extends Activity {
    private WebView web;
    private File work,output;
    private PyObject core;
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        work=new File(getCacheDir(),"studio");work.mkdirs();
        for(String n:new String[]{"in","out"}){
            File[] old=new File(work,n).listFiles();
            if(old!=null)for(File f:old)f.delete();
        }
        web=new WebView(this);
        web.setBackgroundColor(Color.rgb(17,17,23));
        web.setOnApplyWindowInsetsListener((v,i)->{
            v.setPadding(i.getSystemWindowInsetLeft(),i.getSystemWindowInsetTop(),
                         i.getSystemWindowInsetRight(),i.getSystemWindowInsetBottom());
            return i;
        });
        setContentView(web);
        WebSettings s=web.getSettings();
        s.setJavaScriptEnabled(true);s.setAllowFileAccess(false);s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
                Uri u=r.getUrl();
                String p=u.getPath();
                if("https".equals(u.getScheme()) && "studio.invalid".equals(u.getAuthority())
                        && p!=null && p.matches("/(index\\.html|app\\.js|style\\.css|[a-z]+_icon\\.png)")){
                    String mime=p.endsWith("js")?"application/javascript":p.endsWith("png")?"image/png":
                        p.endsWith("css")?"text/css":"text/html";
                    try{return new WebResourceResponse(mime,"UTF-8",getAssets().open(p.substring(1)));}
                    catch(IOException ignored){}
                }
                return new WebResourceResponse("text/plain","UTF-8",new ByteArrayInputStream(new byte[0]));
            }
        });
        web.setWebChromeClient(new WebChromeClient());
        web.addJavascriptInterface(new Bridge(),"Studio");
        worker.execute(()->{
            if(!Python.isStarted())Python.start(new AndroidPlatform(getApplicationContext()));
            core=Python.getInstance().getModule("core.runtime");
            String id=Settings.Secure.getString(getContentResolver(),Settings.Secure.ANDROID_ID);
            if(id==null)throw new IllegalStateException("No Android ID");
            String device=core.callAttr("sha","studio:"+id).toString();
            core.callAttr("init",BuildConfig.FLAVOR,device,BuildConfig.PUBLIC_KEY,
                    getNoBackupFilesDir().getAbsolutePath(),work.getAbsolutePath(),this);
            runOnUiThread(()->web.loadUrl("https://studio.invalid/index.html"));
        });
    }
    public boolean verifySig(String pub,String payload,String sig){
        Ed25519Signer verifier=new Ed25519Signer();
        verifier.init(false,new Ed25519PublicKeyParameters(Base64.decode(pub,0),0));
        byte[] msg=Base64.decode(payload,Base64.URL_SAFE);
        verifier.update(msg,0,msg.length);
        return verifier.verifySignature(Base64.decode(sig,Base64.URL_SAFE));
    }
    public String post(String path,String json){
        HttpsURLConnection c=null;
        try{
            if(!path.equals("activate")&&!path.equals("verify"))return "400\n";
            c=(HttpsURLConnection)new URL(BuildConfig.LICENSE_API_URL+path).openConnection();
            c.setInstanceFollowRedirects(false);c.setConnectTimeout(6000);c.setReadTimeout(6000);
            c.setRequestMethod("POST");c.setDoOutput(true);
            c.setRequestProperty("Content-Type","application/json");
            try(OutputStream to=c.getOutputStream()){to.write(json.getBytes(StandardCharsets.UTF_8));}
            int code=c.getResponseCode();
            try(InputStream in=code<400?c.getInputStream():c.getErrorStream()){
                ByteArrayOutputStream b=new ByteArrayOutputStream();
                if(in!=null){byte[] buf=new byte[4096];int n;
                    while(b.size()<32768 && (n=in.read(buf))!=-1)b.write(buf,0,n);}
                return code+"\n"+b.toString("UTF-8");
            }
        }catch(IOException e){return "0\n";}finally{if(c!=null)c.disconnect();}
    }
    public final class Bridge {
        @JavascriptInterface public void call(int id,String json){
            worker.execute(()->{
                String result=core.callAttr("request",json).toString();
                if(result.length()<=128000)js("window.completed("+id+","+result+")");
                else for(int start=0;start<result.length();){
                    int end=Math.min(start+128000,result.length());
                    if(Character.isHighSurrogate(result.charAt(end-1)))end--;
                    js("window.chunk("+id+","+JSONObject.quote(result.substring(start,end))+","+(end==result.length())+")");
                    start=end;
                }
            });
        }
        @JavascriptInterface public void openBot(){
            runOnUiThread(()->{
                try{ startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse("https://t.me/livermoretool_bot?start="+BuildConfig.FLAVOR))); }
                catch(ActivityNotFoundException e){android.widget.Toast.makeText(MainActivity.this,"Откройте @livermoretool_bot",android.widget.Toast.LENGTH_LONG).show();}
            });
        }
        @JavascriptInterface public void pick(boolean multi){
            runOnUiThread(()->startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE,multi),1));
        }
        @JavascriptInterface public void save(String name){
            if(!name.equals(new File(name).getName()) || name.equals("..") || name.equals("."))return;
            output=new File(new File(work,"out"),name);
            runOnUiThread(()->startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("application/octet-stream").putExtra(Intent.EXTRA_TITLE,name),2));
        }
    }
    private void js(String code){runOnUiThread(()->{if(!isDestroyed())web.evaluateJavascript(code,null);});}
    private void copy(InputStream from,OutputStream to)throws IOException {
        try(InputStream src=from;OutputStream dst=to){
            byte[] buf=new byte[131072];int n;
            while((n=src.read(buf))!=-1)dst.write(buf,0,n);
        }
    }
    private String read(Uri uri)throws IOException{
        if(!"content".equals(uri.getScheme()))throw new IOException();
        String n=null;
        try(Cursor c=getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
            if(c!=null && c.moveToFirst())n=c.getString(0);
        }
        if(n==null || n.length()>150 || n.contains("/") || n.contains("\\") || n.contains(":"))throw new IOException();
        n=UUID.randomUUID().toString().replace("-","").substring(0,12)+"_"+n;
        copy(getContentResolver().openInputStream(uri),new FileOutputStream(new File(new File(work,"in"),n)));
        return n;
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(result!=RESULT_OK || data==null){js("window.filesReady(null)");return;}
        worker.execute(()->{
            try{
                if(request==2){
                    copy(new FileInputStream(output),getContentResolver().openOutputStream(data.getData(),"wt"));
                    js("window.filesReady(true)");
                }else{
                    JSONArray names=new JSONArray();
                    ClipData clips=data.getClipData();
                    if(clips==null)names.put(read(data.getData()));
                    else for(int i=0;i<clips.getItemCount();i++)names.put(read(clips.getItemAt(i).getUri()));
                    js("window.filesReady("+names+")");
                }
            }catch(Exception e){js("window.filesReady(false)");}
        });
    }
    @Override protected void onDestroy(){
        web.removeJavascriptInterface("Studio");web.destroy();worker.shutdown();super.onDestroy();
    }
}
