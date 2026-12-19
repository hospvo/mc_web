package cz.mcweb.link;

import org.bukkit.Bukkit;
import org.bukkit.ChatColor;
import org.bukkit.command.Command;
import org.bukkit.command.CommandExecutor;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.plugin.java.JavaPlugin;
import org.bukkit.scheduler.BukkitTask;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class MCWebLinkPlugin extends JavaPlugin implements Listener, CommandExecutor {
    private final HttpClient httpClient = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(8))
            .build();
    private final Map<UUID, BukkitTask> heartbeatTasks = new ConcurrentHashMap<>();

    private String webUrl;
    private String apiKey;
    private int serverId;
    private int heartbeatSeconds;
    private boolean promptUnlinked;

    @Override
    public void onEnable() {
        saveDefaultConfig();
        loadPluginConfig();

        if (getCommand("webcode") != null) {
            getCommand("webcode").setExecutor(this);
        }
        Bukkit.getPluginManager().registerEvents(this, this);

        for (Player player : Bukkit.getOnlinePlayers()) {
            startSession(player, false);
        }
    }

    @Override
    public void onDisable() {
        heartbeatTasks.values().forEach(BukkitTask::cancel);
        heartbeatTasks.clear();

        List<CompletableFuture<Void>> futures = new ArrayList<>();
        for (Player player : Bukkit.getOnlinePlayers()) {
            futures.add(endSession(player));
        }

        try {
            CompletableFuture.allOf(futures.toArray(new CompletableFuture[0])).get(3, TimeUnit.SECONDS);
        } catch (Exception ignored) {
            // Server shutdown should not be blocked by web connectivity.
        }
    }

    private void loadPluginConfig() {
        reloadConfig();
        webUrl = trimTrailingSlash(getConfig().getString("web-url", "http://localhost:5000"));
        serverId = getConfig().getInt("server-id", 0);
        apiKey = getConfig().getString("api-key", "");
        heartbeatSeconds = Math.max(15, getConfig().getInt("heartbeat-seconds", 60));
        promptUnlinked = getConfig().getBoolean("prompt-unlinked", true);

        if (serverId <= 0 || apiKey.isBlank() || apiKey.equals("paste-key-from-web-admin")) {
            getLogger().warning("MCWebLink is not configured yet. Fill web-url, server-id and api-key in config.yml.");
        }
    }

    @Override
    public boolean onCommand(CommandSender sender, Command command, String label, String[] args) {
        if (args.length > 0 && args[0].equalsIgnoreCase("reload")) {
            if (!sender.hasPermission("mcweb.admin")) {
                sender.sendMessage(ChatColor.RED + "Na to nemas opravneni.");
                return true;
            }
            loadPluginConfig();
            sender.sendMessage(ChatColor.GREEN + "MCWebLink konfigurace byla nactena znovu.");
            return true;
        }

        if (!(sender instanceof Player player)) {
            sender.sendMessage("Tento prikaz muze pouzit pouze hrac. Admin muze pouzit /webcode reload.");
            return true;
        }

        if (!isConfigured()) {
            player.sendMessage(ChatColor.RED + "Propojeni s webem zatim neni nakonfigurovane.");
            return true;
        }

        createLinkCode(player);
        return true;
    }

    @EventHandler
    public void onPlayerJoin(PlayerJoinEvent event) {
        startSession(event.getPlayer(), true);
    }

    @EventHandler
    public void onPlayerQuit(PlayerQuitEvent event) {
        BukkitTask task = heartbeatTasks.remove(event.getPlayer().getUniqueId());
        if (task != null) {
            task.cancel();
        }
        endSession(event.getPlayer());
    }

    private void createLinkCode(Player player) {
        player.sendMessage(ChatColor.GRAY + "Vytvarim overovaci kod...");
        CompletableFuture.supplyAsync(() -> postJson("/api/minecraft/link-code", playerJson(player)))
                .thenAccept(response -> runSync(() -> handleLinkCodeResponse(player, response)))
                .exceptionally(error -> {
                    runSync(() -> player.sendMessage(ChatColor.RED + "Web ted neodpoveda. Zkuste to prosim pozdeji."));
                    getLogger().warning("Failed to create link code for " + player.getName() + ": " + error.getMessage());
                    return null;
                });
    }

    private void handleLinkCodeResponse(Player player, String response) {
        if (readBoolean(response, "already_verified")) {
            player.sendMessage(ChatColor.GREEN + "Tvuj Minecraft ucet uz je s webem propojeny.");
            return;
        }

        String code = readString(response, "code");
        if (code == null || code.isBlank()) {
            String error = readString(response, "error");
            player.sendMessage(ChatColor.RED + "Kod se nepodarilo vytvorit: " + (error == null ? "neznamy problem" : error));
            return;
        }

        player.sendMessage(ChatColor.GREEN + "Tvuj webovy kod je: " + ChatColor.WHITE + ChatColor.BOLD + code);
        player.sendMessage(ChatColor.GRAY + "Prihlas se na web, otevri dashboard a zadej tento kod. Plati 15 minut.");
    }

    private void startSession(Player player, boolean notifyIfUnlinked) {
        if (!isConfigured()) {
            return;
        }

        CompletableFuture.supplyAsync(() -> postJson("/api/minecraft/session/start", playerJson(player)))
                .thenAccept(response -> {
                    if (readBoolean(response, "linked")) {
                        scheduleHeartbeat(player);
                    } else if (notifyIfUnlinked && promptUnlinked) {
                        runSync(() -> player.sendMessage(ChatColor.YELLOW + "Propojeni s webem: pouzij /webcode a zadej kod na webu."));
                        scheduleLinkCheck(player);
                    } else {
                        scheduleLinkCheck(player);
                    }
                })
                .exceptionally(error -> {
                    getLogger().warning("Failed to start web session for " + player.getName() + ": " + error.getMessage());
                    return null;
                });
    }

    private CompletableFuture<Void> endSession(Player player) {
        if (!isConfigured()) {
            return CompletableFuture.completedFuture(null);
        }

        return CompletableFuture.runAsync(() -> {
            try {
                postJson("/api/minecraft/session/end", playerJson(player));
            } catch (RuntimeException error) {
                getLogger().warning("Failed to end web session for " + player.getName() + ": " + error.getMessage());
            }
        });
    }

    private void scheduleHeartbeat(Player player) {
        BukkitTask oldTask = heartbeatTasks.remove(player.getUniqueId());
        if (oldTask != null) {
            oldTask.cancel();
        }

        long periodTicks = heartbeatSeconds * 20L;
        BukkitTask task = Bukkit.getScheduler().runTaskTimerAsynchronously(this, () -> {
            if (!player.isOnline()) {
                BukkitTask existing = heartbeatTasks.remove(player.getUniqueId());
                if (existing != null) {
                    existing.cancel();
                }
                return;
            }
            try {
                postJson("/api/minecraft/session/heartbeat", playerJson(player));
            } catch (RuntimeException error) {
                getLogger().warning("Failed to send heartbeat for " + player.getName() + ": " + error.getMessage());
            }
        }, periodTicks, periodTicks);
        heartbeatTasks.put(player.getUniqueId(), task);
    }

    private void scheduleLinkCheck(Player player) {
        BukkitTask oldTask = heartbeatTasks.remove(player.getUniqueId());
        if (oldTask != null) {
            oldTask.cancel();
        }

        long periodTicks = 30L * 20L;
        BukkitTask task = Bukkit.getScheduler().runTaskTimerAsynchronously(this, () -> {
            if (!player.isOnline()) {
                BukkitTask existing = heartbeatTasks.remove(player.getUniqueId());
                if (existing != null) {
                    existing.cancel();
                }
                return;
            }

            try {
                String response = postJson("/api/minecraft/session/start", playerJson(player));
                if (readBoolean(response, "linked")) {
                    runSync(() -> player.sendMessage(ChatColor.GREEN + "Minecraft ucet je propojeny s webem. Playtime se zacal pocitat."));
                    scheduleHeartbeat(player);
                }
            } catch (RuntimeException error) {
                getLogger().warning("Failed to check web link for " + player.getName() + ": " + error.getMessage());
            }
        }, periodTicks, periodTicks);
        heartbeatTasks.put(player.getUniqueId(), task);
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

    private String playerJson(Player player) {
        return "{"
                + "\"server_id\":" + serverId + ","
                + "\"minecraft_uuid\":\"" + escapeJson(player.getUniqueId().toString()) + "\","
                + "\"minecraft_name\":\"" + escapeJson(player.getName()) + "\""
                + "}";
    }

    private boolean isConfigured() {
        return serverId > 0 && apiKey != null && !apiKey.isBlank() && !apiKey.equals("paste-key-from-web-admin")
                && webUrl != null && !webUrl.isBlank();
    }

    private void runSync(Runnable runnable) {
        if (!isEnabled()) {
            return;
        }
        Bukkit.getScheduler().runTask(this, runnable);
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
