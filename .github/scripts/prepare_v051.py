from pathlib import Path
import sys

root = Path(sys.argv[1])
main = root / "app/src/main/java/com/orbitai/mobile/MainActivity.java"
src = main.read_text(encoding="utf-8")
start = src.index("    private void callGemini(")
end = src.index("    @Override public void onRequestPermissionsResult", start)
method = r'''    private void callGemini(String prompt, String context, String callbackId) {
        String key = prefs.getString("api_key", "");
        if (key.isEmpty()) {
            deliverAIResponse(callbackId, null, "Add your Gemini API key in Orbit Settings first.");
            return;
        }

        String answer = null;
        String error = null;
        for (int attempt = 1; attempt <= 3; attempt++) {
            HttpURLConnection conn = null;
            try {
                URL url = new URL("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent");
                conn = (HttpURLConnection) url.openConnection();
                conn.setRequestMethod("POST");
                conn.setConnectTimeout(30000);
                conn.setReadTimeout(90000);
                conn.setDoOutput(true);
                conn.setUseCaches(false);
                conn.setInstanceFollowRedirects(true);
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                conn.setRequestProperty("Accept", "application/json");
                conn.setRequestProperty("x-goog-api-key", key);

                String instruction = "You are Orbit, a helpful personal AI assistant. Be conversational and natural, concise unless detail is needed. You are software, not conscious or alive. Never claim to have done actions you did not do. You can help plan and edit only the user's Orbit workspace when asked. Ask before consequential external actions. For normal conversation, reply in plain text. If the user explicitly asks you to create or edit a workspace file or add a task, return ONLY valid JSON with the fields message and actions; actions may contain type write_file, append_file, or create_task, plus the matching name, content, or text fields. Never use paths, shell commands, or actions outside the Orbit workspace.\n\nPersistent user context and current workspace:\n" + context + "\n\nUser says:\n" + prompt;
                JSONObject body = new JSONObject();
                body.put("contents", new JSONArray().put(new JSONObject().put("role", "user").put("parts", new JSONArray().put(new JSONObject().put("text", instruction)))));
                body.put("generationConfig", new JSONObject().put("temperature", 0.8).put("maxOutputTokens", 900));

                byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                conn.setFixedLengthStreamingMode(bytes.length);
                try (OutputStream os = conn.getOutputStream()) { os.write(bytes); }

                int code = conn.getResponseCode();
                InputStream stream = code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream();
                StringBuilder out = new StringBuilder();
                if (stream != null) {
                    try (BufferedReader br = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8))) {
                        String line;
                        while ((line = br.readLine()) != null) out.append(line);
                    }
                }
                JSONObject response = out.length() == 0 ? new JSONObject() : new JSONObject(out.toString());
                if (code < 200 || code >= 300) {
                    String detail = response.optJSONObject("error") == null
                        ? "Gemini request failed."
                        : response.getJSONObject("error").optString("message", "Gemini request failed.");
                    error = "Google returned HTTP " + code + ": " + detail;
                    break;
                }

                JSONArray candidates = response.optJSONArray("candidates");
                if (candidates == null || candidates.length() == 0) {
                    error = "Google connected, but Gemini returned no answer. Check model access and API quota.";
                    break;
                }
                JSONObject content = candidates.getJSONObject(0).optJSONObject("content");
                JSONArray responseParts = content == null ? null : content.optJSONArray("parts");
                StringBuilder answerText = new StringBuilder();
                if (responseParts != null) {
                    for (int i = 0; i < responseParts.length(); i++) {
                        String piece = responseParts.getJSONObject(i).optString("text", "");
                        if (!piece.isEmpty()) {
                            if (answerText.length() > 0) answerText.append("\n");
                            answerText.append(piece);
                        }
                    }
                }
                answer = answerText.toString().trim();
                if (answer.isEmpty()) error = "Gemini returned no text. Check the model response and API quota.";
                break;
            } catch (Exception e) {
                error = "Connection attempt " + attempt + " of 3 failed: " + e.getClass().getSimpleName()
                    + (e.getMessage() == null ? "" : ": " + e.getMessage());
                if (attempt < 3) {
                    try { Thread.sleep(1000L * attempt); }
                    catch (InterruptedException interrupted) { Thread.currentThread().interrupt(); break; }
                }
            } finally {
                if (conn != null) conn.disconnect();
            }
        }
        deliverAIResponse(callbackId, answer, error == null ? "Orbit could not get a response. Check your internet connection and try again." : error);
    }

    private void deliverAIResponse(String callbackId, String answer, String error) {
        final String a = answer, err = error;
        runOnUiThread(() -> {
            if (webView == null) return;
            String js = "window.onOrbitAIResponse(" + JSONObject.quote(callbackId) + "," + (err == null ? "true" : "false") + "," + JSONObject.quote(err == null ? a : err) + ")";
            webView.evaluateJavascript(js, null);
        });
    }

'''
src = src[:start] + method + src[end:]
main.write_text(src, encoding="utf-8")

gradle = root / "app/build.gradle"
g = gradle.read_text(encoding="utf-8").replace("versionCode 2", "versionCode 3").replace("versionName '0.5.0'", "versionName '0.5.1'")
gradle.write_text(g, encoding="utf-8")

service = root / "app/src/main/java/com/orbitai/mobile/OrbitVoiceService.java"
s = service.read_text(encoding="utf-8")
s = s.replace("conn.setConnectTimeout(15000); conn.setReadTimeout(25000);", "conn.setConnectTimeout(30000); conn.setReadTimeout(90000); conn.setUseCaches(false); conn.setInstanceFollowRedirects(true);")
service.write_text(s, encoding="utf-8")

readme = root / "README.md"
r = readme.read_text(encoding="utf-8")
r += "\n\n## v0.5.1 update\n- Same Android application ID, so this installs as an update over v0.5.0.\n- Gemini requests retry transient connection failures up to three times and allow longer connection/response times.\n- HTTP/API errors include Google's status and error message instead of a generic connection failure.\n- Retries cannot fix an invalid/restricted API key, quota limits, or a network that blocks Google's API.\n"
readme.write_text(r, encoding="utf-8")
