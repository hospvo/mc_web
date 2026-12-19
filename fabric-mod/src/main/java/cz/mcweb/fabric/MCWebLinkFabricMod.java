package cz.mcweb.fabric;

import com.mojang.brigadier.Command;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.permissions.PermissionSet;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.Map;
import java.util.Properties;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class MCWebLinkFabricMod implements ModInitializer {
    private static final String MOD_ID = "mcweblink";

    private final HttpClient httpClient = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(8))
            .build();
    private final ScheduledExecutorService scheduler = Executors.newSingleThreadScheduledExecutor(runnable -> {
        Thread thread = new Thread(runnable, "MCWebLink-Fabric-Heartbeat");
        thread.setDaemon(true);
        return thread;
    });
    private final Map<UUID, ScheduledFuture<?>> heartbeatTasks = new ConcurrentHashMap<>();

    private Path configPath;
    private String webUrl;
    private String apiKey;
    private int serverId;
    private int heartbeatSeconds;
    private boolean promptUnlinked;

    @Override
    public void onInitialize() {
        configPath = FabricLoader.getInstance().getConfigDir().resolve("mcweblink.properties");
        loadConfig();

        CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) ->
                dispatcher.register(Commands.literal("webcode")
                        .executes(context -> {
                            ServerPlayer player = context.getSource().getPlayerOrException();
                            createLinkCode(player);
                            return Command.SINGLE_SUCCESS;
                        })
                        .then(Commands.literal("reload")
                                .requires(source -> source.getPlayer() == null || source.getPlayer().permissions() == PermissionSet.ALL_PERMISSIONS)
                                .executes(context -> {
                                    loadConfig();
                                    context.getSource().sendSuccess(() -> Component.literal("MCWebLink config reloaded."), false);
                                    return Command.SINGLE_SUCCESS;
                                }))));

        ServerPlayConnectionEvents.JOIN.register((handler, sender, server) ->
                startSession(handler.player, server, true));

        ServerPlayConnectionEvents.DISCONNECT.register((handler, server) -> {
            cancelHeartbeat(handler.player.getUUID());
            endSession(handler.player);
        });

        ServerLifecycleEvents.SERVER_STOPPING.register(server -> {
            for (ServerPlayer player : server.getPlayerList().getPlayers()) {
                cancelHeartbeat(player.getUUID());
                endSession(player);
            }
            scheduler.shutdown();
        });
    }

    private void loadConfig() {
        Properties properties = new Properties();

        if (!Files.exists(configPath)) {
            try {
                Files.createDirectories(configPath.getParent());
                properties.setProperty("web-url", "http://localhost:5000");
                properties.setProperty("server-id", "1");
                properties.setProperty("api-key", "paste-key-from-web-admin");
                properties.setProperty("heartbeat-seconds", "60");
                properties.setProperty("prompt-unlinked", "true");
                try (OutputStream outputStream = Files.newOutputStream(configPath)) {
                    properties.store(outputStream, "MCWebLink Fabric configuration");
                }
            } catch (IOException error) {
                System.err.println("[MCWebLink] Failed to create config: " + error.getMessage());
            }
        }

        try (InputStream inputStream = Files.newInputStream(configPath)) {
            properties.load(inputStream);
        } catch (IOException error) {
            System.err.println("[MCWebLink] Failed to load config: " + error.getMessage());
        }

        webUrl = trimTrailingSlash(properties.getProperty("web-url", "http://localhost:5000"));
        apiKey = properties.getProperty("api-key", "");
        serverId = parseInt(properties.getProperty("server-id"), 0);
        heartbeatSeconds = Math.max(15, parseInt(properties.getProperty("heartbeat-seconds"), 60));
        promptUnlinked = Boolean.parseBoolean(properties.getProperty("prompt-unlinked", "true"));

        if (!isConfigured()) {
            System.out.println("[MCWebLink] Fill web-url, server-id and api-key in " + configPath);
        }
    }

    private void createLinkCode(ServerPlayer player) {
        if (!isConfigured()) {
            send(player, "MCWebLink zatim neni nakonfigurovany.");
            return;
        }

        send(player, "Vytvarim overovaci kod...");
        CompletableFuture.supplyAsync(() -> postJson("/api/minecraft/link-code", playerJson(player)))
                .thenAccept(response -> runOnServer(player, () -> handleLinkCodeResponse(player, response)))
                .exceptionally(error -> {
                    runOnServer(player, () -> send(player, "Web ted neodpovida. Zkuste to prosim pozdeji."));
                    System.err.println("[MCWebLink] Failed to create link code for " + playerName(player) + ": " + error.getMessage());
                    return null;
                });
    }

    private void handleLinkCodeResponse(ServerPlayer player, String response) {
        if (readBoolean(response, "already_verified")) {
            send(player, "Tvuj Minecraft ucet uz je s webem propojeny.");
            return;
        }

        String code = readString(response, "code");
        if (code == null || code.isBlank()) {
            String error = readString(response, "error");
            send(player, "Kod se nepodarilo vytvorit: " + (error == null ? "neznamy problem" : error));
            return;
        }

        send(player, "Tvuj webovy kod je: " + code);
        send(player, "Prihlas se na web, otevri dashboard a zadej tento kod. Plati 15 minut.");
    }

    private void startSession(ServerPlayer player, MinecraftServer server, boolean notifyIfUnlinked) {
        if (!isConfigured()) {
            return;
        }

        CompletableFuture.supplyAsync(() -> postJson("/api/minecraft/session/start", playerJson(player)))
                .thenAccept(response -> {
                    if (readBoolean(response, "linked")) {
                        scheduleHeartbeat(player);
                    } else if (notifyIfUnlinked && promptUnlinked) {
                        server.execute(() -> send(player, "Propojeni s webem: pouzij /webcode a zadej kod na webu."));
                        scheduleLinkCheck(player);
                    } else {
                        scheduleLinkCheck(player);
                    }
                })
                .exceptionally(error -> {
                    System.err.println("[MCWebLink] Failed to start web session for " + playerName(player) + ": " + error.getMessage());
                    return null;
                });
    }

    private void endSession(ServerPlayer player) {
        if (!isConfigured()) {
            return;
        }

        CompletableFuture.runAsync(() -> {
            try {
                postJson("/api/minecraft/session/end", playerJson(player));
            } catch (RuntimeException error) {
                System.err.println("[MCWebLink] Failed to end web session for " + playerName(player) + ": " + error.getMessage());
            }
        });
    }

    private void scheduleHeartbeat(ServerPlayer player) {
        cancelHeartbeat(player.getUUID());
        ScheduledFuture<?> task = scheduler.scheduleAtFixedRate(() -> {
            if (player.hasDisconnected()) {
                cancelHeartbeat(player.getUUID());
                return;
            }
            try {
                postJson("/api/minecraft/session/heartbeat", playerJson(player));
            } catch (RuntimeException error) {
                System.err.println("[MCWebLink] Failed to send heartbeat for " + playerName(player) + ": " + error.getMessage());
            }
        }, heartbeatSeconds, heartbeatSeconds, TimeUnit.SECONDS);
        heartbeatTasks.put(player.getUUID(), task);
    }

    private void scheduleLinkCheck(ServerPlayer player) {
        cancelHeartbeat(player.getUUID());
        ScheduledFuture<?> task = scheduler.scheduleAtFixedRate(() -> {
            if (player.hasDisconnected()) {
                cancelHeartbeat(player.getUUID());
                return;
            }

            try {
                String response = postJson("/api/minecraft/session/start", playerJson(player));
                if (readBoolean(response, "linked")) {
                    runOnServer(player, () -> send(player, "Minecraft ucet je propojeny s webem. Playtime se zacal pocitat."));
                    scheduleHeartbeat(player);
                }
            } catch (RuntimeException error) {
                System.err.println("[MCWebLink] Failed to check web link for " + playerName(player) + ": " + error.getMessage());
            }
        }, 30, 30, TimeUnit.SECONDS);
        heartbeatTasks.put(player.getUUID(), task);
    }

    private void cancelHeartbeat(UUID playerUuid) {
        ScheduledFuture<?> task = heartbeatTasks.remove(playerUuid);
        if (task != null) {
            task.cancel(false);
        }
    }

    private String postJson(String path, String jsonBody) {
        HttpRequest request = HttpRequest.newBuilder()
                .uri(URI.create(webUrl + path))
                .timeout(Duration.ofSeconds(10))
                .header("Content-Type", "application/json")
                .header("X-MC-Server-Key", apiKey)
                .POST(HttpRequest.BodyPublishers.ofString(jsonBody))
                .build();

        try {
            HttpResponse<String> response = httpClient.send(request, HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                throw new RuntimeException("HTTP " + response.statusCode() + ": " + response.body());
            }
            return response.body();
        } catch (IOException error) {
            throw new RuntimeException(error);
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
            throw new RuntimeException(error);
        }
    }

    private String playerJson(ServerPlayer player) {
        return "{"
                + "\"server_id\":" + serverId + ","
                + "\"minecraft_uuid\":\"" + escapeJson(player.getUUID().toString()) + "\","
                + "\"minecraft_name\":\"" + escapeJson(playerName(player)) + "\""
                + "}";
    }

    private void runOnServer(ServerPlayer player, Runnable task) {
        player.level().getServer().executeIfPossible(task);
    }

    private String playerName(ServerPlayer player) {
        return player.getGameProfile().name();
    }

    private boolean isConfigured() {
        return serverId > 0
                && apiKey != null
                && !apiKey.isBlank()
                && !apiKey.equals("paste-key-from-web-admin")
                && webUrl != null
                && !webUrl.isBlank();
    }

    private void send(ServerPlayer player, String message) {
        player.sendSystemMessage(Component.literal("[MCWebLink] " + message));
    }

    private int parseInt(String value, int fallback) {
        try {
            return Integer.parseInt(value);
        } catch (NumberFormatException error) {
            return fallback;
        }
    }

    private String trimTrailingSlash(String value) {
        if (value == null || value.isBlank()) {
            return "";
        }
        String trimmed = value.trim();
        while (trimmed.endsWith("/")) {
            trimmed = trimmed.substring(0, trimmed.length() - 1);
        }
        return trimmed;
    }

    private String escapeJson(String value) {
        return value.replace("\\", "\\\\").replace("\"", "\\\"");
    }

    private String readString(String json, String key) {
        Pattern pattern = Pattern.compile("\"" + Pattern.quote(key) + "\"\\s*:\\s*\"([^\"]*)\"");
        Matcher matcher = pattern.matcher(json == null ? "" : json);
        return matcher.find() ? matcher.group(1) : null;
    }

    private boolean readBoolean(String json, String key) {
        Pattern pattern = Pattern.compile("\"" + Pattern.quote(key) + "\"\\s*:\\s*(true|false)");
        Matcher matcher = pattern.matcher(json == null ? "" : json);
        return matcher.find() && Boolean.parseBoolean(matcher.group(1));
    }
}
