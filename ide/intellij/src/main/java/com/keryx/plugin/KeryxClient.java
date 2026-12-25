package com.keryx.plugin;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonSyntaxException;
import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;

/** Minimal HTTP client for the local Keryx backend. */
public final class KeryxClient {
    private static final Duration CONNECT_TIMEOUT = Duration.ofSeconds(8);
    private static final Duration REQUEST_TIMEOUT = Duration.ofSeconds(120);

    private final String endpoint;
    private final HttpClient http;

    public KeryxClient(String endpoint) {
        this.endpoint = endpoint.replaceAll("/+$", "");
        this.http = HttpClient.newBuilder().connectTimeout(CONNECT_TIMEOUT).build();
    }

    public JsonObject get(String path) throws IOException, InterruptedException {
        return request("GET", path, null);
    }

    public JsonObject post(String path, JsonObject body) throws IOException, InterruptedException {
        return request("POST", path, body);
    }

    private JsonObject request(String method, String path, JsonObject body)
            throws IOException, InterruptedException {
        HttpRequest.Builder builder = HttpRequest.newBuilder()
                .uri(URI.create(endpoint + path))
                .timeout(REQUEST_TIMEOUT)
                .header("Accept", "application/json")
                .header("User-Agent", "Keryx-IntelliJ/0.3.1");

        if (body == null) {
            builder.method(method, HttpRequest.BodyPublishers.noBody());
        } else {
            builder.header("Content-Type", "application/json");
            builder.method(method, HttpRequest.BodyPublishers.ofString(body.toString(), StandardCharsets.UTF_8));
        }

        HttpResponse<String> response = http.send(
                builder.build(),
                HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8)
        );

        JsonObject payload;
        try {
            payload = JsonParser.parseString(response.body()).getAsJsonObject();
        } catch (JsonSyntaxException | IllegalStateException exception) {
            throw new IOException("后端返回的不是 JSON（HTTP " + response.statusCode() + "）。", exception);
        }

        if (response.statusCode() >= 400) {
            throw new IOException(errorMessage(payload, "HTTP " + response.statusCode()));
        }
        if (!payload.has("ok") || !payload.get("ok").getAsBoolean()) {
            throw new IOException(errorMessage(payload, "后端返回失败响应。"));
        }
        return payload;
    }

    private static String errorMessage(JsonObject payload, String fallback) {
        if (payload.has("error") && payload.get("error").isJsonObject()) {
            JsonObject error = payload.getAsJsonObject("error");
            if (error.has("message")) {
                return error.get("message").getAsString();
            }
        }
        if (payload.has("detail")) {
            return payload.get("detail").toString();
        }
        return fallback;
    }
}
