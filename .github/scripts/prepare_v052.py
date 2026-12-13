from pathlib import Path
import sys

r=Path(sys.argv[1])
p=r/'app/src/main/java/com/orbitai/mobile/MainActivity.java'
s=p.read_text()
s=s.replace('private final ExecutorService network = Executors.newSingleThreadExecutor();','private final ExecutorService network = Executors.newFixedThreadPool(3);')
s=s.replace('@JavascriptInterface public String getApiKey() { return prefs.getString("api_key", ""); }','@JavascriptInterface public boolean hasApiKey() { return !prefs.getString("api_key", "").isEmpty(); }')
a=s.index('    private void callGemini(')
b=s.index('    @Override public void onRequestPermissionsResult',a)
m=r'''    private void callGemini(String prompt, String context, String callbackId) {
        String key = prefs.getString("api_key", "");
        if (key.isEmpty()) { deliverAIResponse(callbackId, null, "Add your Gemini API key in Orbit Settings first."); return; }
        String answer = null, error = null;
        for (int attempt=1; attempt<=2; attempt++) {
            HttpURLConnection c = null;
            try {
                c=(HttpURLConnection)new URL("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent").openConnection();
                c.setRequestMethod("POST"); c.setConnectTimeout(20000); c.setReadTimeout(60000);
                c.setDoOutput(true); c.setUseCaches(false); c.setInstanceFollowRedirects(true);
                c.setRequestProperty("Content-Type","application/json; charset=utf-8");
                c.setRequestProperty("Accept","application/json"); c.setRequestProperty("x-goog-api-key",key);
                String ctx=context==null?"":context, ask=prompt==null?"":prompt;
                if(ctx.length()>9000)ctx=ctx.substring(0,9000); if(ask.length()>12000)ask=ask.substring(0,12000);
                String instruction="You are Orbit, a helpful personal AI assistant. Reply naturally and clearly, concise by default. You are software, not conscious or alive. Never claim actions you did not perform. You may create or edit only files and tasks inside the Orbit workspace, and only when explicitly asked. For normal conversation, reply in plain text. If explicitly asked to create/edit a workspace file or add a task, return ONLY valid JSON with fields message and actions. Allowed action types: write_file, append_file, create_task. Never use shell commands, paths, or actions outside the Orbit workspace.\n\nSaved memory and current workspace:\n"+ctx+"\n\nUser says:\n"+ask;
                JSONObject body=new JSONObject();
                body.put("contents",new JSONArray().put(new JSONObject().put("role","user").put("parts",new JSONArray().put(new JSONObject().put("text",instruction)))));
                body.put("generationConfig",new JSONObject().put("maxOutputTokens",700));
                byte[] bytes=body.toString().getBytes(StandardCharsets.UTF_8); c.setFixedLengthStreamingMode(bytes.length);
                try(OutputStream os=c.getOutputStream()){os.write(bytes);}
                int code=c.getResponseCode(); InputStream in=code>=200&&code<300?c.getInputStream():c.getErrorStream();
                StringBuilder raw=new StringBuilder();
                if(in!=null)try(BufferedReader br=new BufferedReader(new InputStreamReader(in,StandardCharsets.UTF_8))){String line;while((line=br.readLine())!=null)raw.append(line);}
                JSONObject response=raw.length()==0?new JSONObject():new JSONObject(raw.toString());
                if(code<200||code>=300){
                    String detail=response.optJSONObject("error")==null?"No error details returned.":response.getJSONObject("error").optString("message","No error details returned.");
                    if(code==400)error="Gemini rejected the request (HTTP 400). Check request format and API key restrictions. "+detail;
                    else if(code==401||code==403)error="Gemini rejected the API key or permissions (HTTP "+code+"). Check the key in Google AI Studio. "+detail;
                    else if(code==404)error="Gemini model is unavailable to this API project (HTTP 404). "+detail;
                    else if(code==429)error="Gemini quota or rate limit reached (HTTP 429). Wait and check project limits. "+detail;
                    else error="Google Gemini returned HTTP "+code+": "+detail;
                    if(code>=500&&attempt<2){c.disconnect();c=null;Thread.sleep(700);continue;} break;
                }
                JSONArray candidates=response.optJSONArray("candidates");
                if(candidates==null||candidates.length()==0){error="Gemini connected but returned no answer. Check model access and quota.";break;}
                JSONObject content=candidates.getJSONObject(0).optJSONObject("content");
                JSONArray parts=content==null?null:content.optJSONArray("parts"); StringBuilder result=new StringBuilder();
                if(parts!=null)for(int i=0;i<parts.length();i++){JSONObject part=parts.optJSONObject(i);String t=part==null?"":part.optString("text","");if(!t.isEmpty()){if(result.length()>0)result.append("\n");result.append(t);}}
                answer=result.toString().trim(); if(answer.isEmpty())error="Gemini connected but returned no text. Try a shorter message."; break;
            } catch(java.net.UnknownHostException e){error="Can't reach Google's Gemini server. Check this phone's internet connection.";break;}
              catch(java.net.SocketTimeoutException e){error=attempt<2?"Gemini timed out. Retrying once…":"Gemini timed out twice. Check your connection and try again.";if(attempt<2)try{Thread.sleep(400);}catch(InterruptedException x){Thread.currentThread().interrupt();break;}}
              catch(Exception e){error="Gemini request failed: "+e.getClass().getSimpleName()+(e.getMessage()==null?"":" - "+e.getMessage());break;}
            finally{if(c!=null)c.disconnect();}
        }
        deliverAIResponse(callbackId,answer,error==null?"Orbit could not get a response. Check your internet connection and try again.":error);
    }
    private void deliverAIResponse(String callbackId,String answer,String error){
        final String a=answer,err=error;
        runOnUiThread(()->{if(webView==null)return;String js="window.onOrbitAIResponse("+JSONObject.quote(callbackId)+","+(err==null?"true":"false")+","+JSONObject.quote(err==null?a:err)+")";webView.evaluateJavascript(js,null);});
    }

'''
s=s[:a]+m+s[b:]
s=s.replace('network.shutdown();','network.shutdownNow();')
p.write_text(s)

# Service: shorter request timeouts are avoided, and one-off speech doesn't leave the
# persistent background assistant notification running forever.
p=r/'app/src/main/java/com/orbitai/mobile/OrbitVoiceService.java'
s=p.read_text()
s=s.replace('import android.speech.tts.TextToSpeech;','import android.speech.tts.TextToSpeech;\nimport android.speech.tts.UtteranceProgressListener;')
s=s.replace('private String queuedSpeech = "";','private String queuedSpeech = "";\n    private boolean stopAfterSpeech = false;')
s=s.replace('if (ACTION_STOP.equals(action)) { stopSelf(); return START_NOT_STICKY; }\n        startForeground(NOTIFICATION_ID, buildNotification("Background assistant is on"));\n        if (ACTION_SPEAK.equals(action)) { String text = intent.getStringExtra("text"); if (text != null && !text.trim().isEmpty()) speak(text); }\n        if (ACTION_START.equals(action)) { handler.removeCallbacks(checkIn); scheduleNext(); }','''if (ACTION_STOP.equals(action)) { prefs.edit().putBoolean("background_running", false).apply(); handler.removeCallbacks(checkIn); stopForeground(true); stopSelf(); return START_NOT_STICKY; }
        boolean background=prefs.getBoolean("background_running",false);
        if(ACTION_START.equals(action)){background=true;prefs.edit().putBoolean("background_running",true).apply();}
        stopAfterSpeech=ACTION_SPEAK.equals(action)&&!background;
        startForeground(NOTIFICATION_ID,buildNotification(background?"Background assistant is on":"Preparing voice reply"));
        if(ACTION_SPEAK.equals(action)){String text=intent.getStringExtra("text");if(text!=null&&!text.trim().isEmpty())speak(text);else if(stopAfterSpeech)stopSelf();}
        if(ACTION_START.equals(action)){handler.removeCallbacks(checkIn);scheduleNext();}''')
s=s.replace('conn.setConnectTimeout(15000); conn.setReadTimeout(25000); conn.setDoOutput(true);','conn.setConnectTimeout(20000); conn.setReadTimeout(60000); conn.setDoOutput(true); conn.setUseCaches(false); conn.setInstanceFollowRedirects(true);')
s=s.replace('private void speak(String text) { if (ttsReady && tts != null) tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "orbit-" + System.currentTimeMillis()); else queuedSpeech = text; }\n    @Override public void onInit(int status) { if (status == TextToSpeech.SUCCESS) { ttsReady = true; tts.setLanguage(Locale.getDefault()); if (!queuedSpeech.isEmpty()) { String q = queuedSpeech; queuedSpeech = ""; speak(q); } } }','''private void speak(String text){if(ttsReady&&tts!=null){int result=tts.speak(text,TextToSpeech.QUEUE_FLUSH,null,"orbit-"+System.currentTimeMillis());if(result==TextToSpeech.ERROR&&stopAfterSpeech)stopSelf();}else queuedSpeech=text;}
    @Override public void onInit(int status){if(status==TextToSpeech.SUCCESS){ttsReady=true;tts.setLanguage(Locale.getDefault());tts.setOnUtteranceProgressListener(new UtteranceProgressListener(){@Override public void onStart(String id){} @Override public void onDone(String id){if(stopAfterSpeech)handler.post(()->stopSelf());} @Override public void onError(String id){if(stopAfterSpeech)handler.post(()->stopSelf());}});if(!queuedSpeech.isEmpty()){String q=queuedSpeech;queuedSpeech="";speak(q);}}else if(stopAfterSpeech)stopSelf();}''')
s=s.replace('worker.shutdownNow(); super.onDestroy();','prefs.edit().putBoolean("background_running",false).apply(); worker.shutdownNow(); super.onDestroy();')
p.write_text(s)

# Web UI reliability and key handling.
p=r/'app/src/main/assets/www/app.js'; j=p.read_text()
j=j.replace('function renderMessages(){const box=$("messages");box.replaceChildren();for(const m of messages){','function renderMessages(){const box=$("messages");box.replaceChildren();lastReply=[...messages].reverse().find(m=>m.role==="ai")?.text||"";for(const m of messages){')
j=j.replace('function send(){const v=$("prompt").value.trim();if(!v)return;$("prompt").value="";say(v,"user");const id="cb"+Date.now()+Math.random().toString(16).slice(2);pending[id]=true;$("aiStatus").textContent="Orbit is thinking…";if(!window.OrbitNative||!OrbitNative.askAI){say("The native AI connection is unavailable in this build.");$("aiStatus").textContent="AI unavailable";return}OrbitNative.askAI(v,workspaceContext(),id)}','''function send(){const v=$("prompt").value.trim();if(!v)return;$("prompt").value="";say(v,"user");const id="cb"+Date.now()+Math.random().toString(16).slice(2);pending[id]=true;$("aiStatus").textContent="Orbit is thinking…";if(!window.OrbitNative||!OrbitNative.askAI){delete pending[id];say("The native AI connection is unavailable in this build.");$("aiStatus").textContent="AI unavailable";return}try{OrbitNative.askAI(v,workspaceContext(),id);setTimeout(()=>{if(pending[id]){delete pending[id];say("This request took too long. Check your connection and try again.");$("aiStatus").textContent="Timed out"}},95000)}catch(e){delete pending[id];say("Could not start Gemini: "+e.message);$("aiStatus").textContent="AI unavailable"}}''')
j=j.replace('tasks.splice(i,1);set("orbit.tasks",tasks);renderTasks()','tasks.splice(i,1);set("orbit.tasks",tasks);renderTasks();refreshAgentContext()')
j=j.replace('set("orbit.memory","");$("status").textContent="MEMORY CLEARED"','set("orbit.memory","");$("status").textContent="MEMORY CLEARED";refreshAgentContext()')
j=j.replace('URL.revokeObjectURL(a.href)','setTimeout(()=>URL.revokeObjectURL(a.href),1000)')
j=j.replace('if(window.OrbitNative){const saved=OrbitNative.getApiKey();$("aiStatus").textContent=saved?"API key saved":"AI not connected";}','if(window.OrbitNative){const saved=OrbitNative.hasApiKey();$("aiStatus").textContent=saved?"API key saved":"AI not connected";}')
j=j.replace('$("saveKey").onclick=()=>{const key=$("apiKey").value.trim();if(!key){alert("Paste your API key first.");return}OrbitNative.setApiKey(key);','$("saveKey").onclick=()=>{const key=$("apiKey").value.trim();if(!key){alert("Paste your API key first.");return}if(!window.OrbitNative){alert("Native Android bridge is unavailable.");return}OrbitNative.setApiKey(key);')
j=j.replace('$("clearKey").onclick=()=>{OrbitNative.setApiKey("");$("apiKey").value="";alert("Saved key removed.")};','$("clearKey").onclick=()=>{if(!window.OrbitNative)return;OrbitNative.setApiKey("");$("apiKey").value="";$("aiStatus").textContent="AI not connected";alert("Saved key removed.")};')
j=j.replace('$("testKey").onclick=()=>{const id="test"+Date.now();$("aiStatus").textContent="Testing…";pending[id]=true;OrbitNative.askAI("Reply with exactly: Orbit connection test successful.","Connection test only.",id)};','$("testKey").onclick=()=>{if(!window.OrbitNative||!OrbitNative.hasApiKey()){alert("Save your Gemini API key first.");return}const id="test"+Date.now();$("aiStatus").textContent="Testing…";pending[id]=true;try{OrbitNative.askAI("Reply with exactly: Orbit connection test successful.","Connection test only.",id)}catch(e){delete pending[id];$("aiStatus").textContent="Test failed";alert(e.message)}};')
j=j.replace('$("proactive").checked=get("orbit.proactive",false);$("interval").value=String(get("orbit.interval",4));','$("proactive").checked=get("orbit.proactive",false);$("interval").value=String(get("orbit.interval",4));if($("speakReplies"))$("speakReplies").checked=get("orbit.speakReplies",true);if($("speakReplies"))$("speakReplies").onchange=()=>set("orbit.speakReplies",$("speakReplies").checked);')
j=j.replace('b.onclick=()=>{document.querySelectorAll(".tab,.panel").forEach(x=>x.classList.remove("active"));b.classList.add("active");$(b.dataset.tab).classList.add("active")}','b.onclick=()=>{document.querySelectorAll(".tab,.panel").forEach(x=>x.classList.remove("active"));document.querySelectorAll(".tab").forEach(x=>x.setAttribute("aria-selected","false"));b.classList.add("active");b.setAttribute("aria-selected","true");$(b.dataset.tab).classList.add("active")}')
p.write_text(j)

p=r/'app/src/main/assets/www/index.html'; h=p.read_text()
h=h.replace('<div class="setting-card"><h3>Background voice</h3>','<div class="setting-card"><h3>Voice replies</h3><label class="checkrow"><input id="speakReplies" type="checkbox" checked> Speak Orbit replies automatically</label><p class="hint">Uses Android text-to-speech. Speak last reply still works when automatic speech is off.</p></div><div class="setting-card"><h3>Background voice</h3>')
h=h.replace('ORBIT / BUILD 0.5','ORBIT / BUILD 0.5.2');p.write_text(h)

p=r/'app/build.gradle';g=p.read_text().replace('versionCode 2','versionCode 4').replace("versionName '0.5.0'","versionName '0.5.2'");p.write_text(g)
p=r/'README.md';p.write_text(p.read_text()+'''
\n## v0.5.2 update\n- Gemini requests run concurrently rather than queueing behind one network thread.\n- Faster default response budget, bounded context, actionable API-key/model/quota/network errors, and one retry for transient failures.\n- The raw API key is no longer returned to the WebView.\n- Voice replies can be switched on/off; one-off speech ends its temporary service after playback.\n- Existing app ID is retained, so this is an update to the installed app.\n''')
