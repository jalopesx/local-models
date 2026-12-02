package org.jalopesx.model;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class LocalLlmClient {

    private final String endpointUrl;
    private final String model;
    private final HttpClient httpClient;

    public LocalLlmClient(int port, String model) {
        this.endpointUrl = "http://localhost:" + port + "/v1/chat/completions";
        this.model = model;
        this.httpClient = HttpClient.newBuilder()
                .connectTimeout(Duration.ofSeconds(10))
                .build();
    }

    public String chat(String systemPrompt, String userPrompt, double temperature)
            throws IOException, InterruptedException {

        String payload = String.format(
                java.util.Locale.US,
                """
                        {
                          "model": "%s",
                          "temperature": %.2f,
                          "messages": [
                            {"role": "system", "content": "%s"},
                            {"role": "user", "content": "%s"}
                          ]
                        }
                        """,
                escapeJson(model),
                temperature,
                escapeJson(systemPrompt),
                escapeJson(userPrompt));

        HttpRequest request = HttpRequest.newBuilder()
                .uri(URI.create(endpointUrl))
                .header("Content-Type", "application/json")
                .header("Authorization", "Bearer local-key")
                .timeout(Duration.ofSeconds(120))
                .POST(HttpRequest.BodyPublishers.ofString(payload))
                .build();

        HttpResponse<String> response = httpClient.send(
                request, HttpResponse.BodyHandlers.ofString());

        if (response.statusCode() < 200 || response.statusCode() >= 300) {
            throw new IOException("Erro HTTP " + response.statusCode() + ": " + response.body());
        }

        return extractContent(response.body());
    }

    private static String extractContent(String jsonBody) {
        // Extrai o campo "content" da resposta sem depender de bibliotecas JSON externas
        Matcher matcher = Pattern.compile("\"content\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"").matcher(jsonBody);
        if (matcher.find()) {
            return unescapeJson(matcher.group(1));
        }
        return jsonBody;
    }

    private static String escapeJson(String text) {
        if (text == null)
            return "";
        return text
                .replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r")
                .replace("\t", "\\t");
    }

    private static String unescapeJson(String text) {
        return text
                .replace("\\n", "\n")
                .replace("\\r", "\r")
                .replace("\\t", "\t")
                .replace("\\\"", "\"")
                .replace("\\\\", "\\");
    }

    public static void main(String[] args) {
        LocalLlmClient client = new LocalLlmClient(8987, "Qwen/Qwen3-14B-AWQ");
        try {
            String resposta = client.chat(
                    "És um assistente técnico direto.",
                    "Resume o que faz uma GPU com 16 GB de VRAM em inferência local.",
                    0.2);
            System.out.println(resposta);
        } catch (Exception e) {
            System.err.println("Falha ao comunicar com o modelo: " + e.getMessage());
        }
    }
}
