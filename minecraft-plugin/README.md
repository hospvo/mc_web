# MCWebLink

Serverovy Minecraft plugin pro propojeni hrace s uctem na webu a pocitani playtime.

## Tok pro hrace

1. Hrac se pripoji na Minecraft server.
2. Ve hre napise `/webcode`.
3. Plugin vytvori sestimistny kod pres web API.
4. Hrac se prihlasi na web, otevře dashboard a zada kod do pole pro pripojeni k serveru.
5. Web propoji jeho webovy ucet s Minecraft UUID/nickem a od te chvile prijima playtime.

## Konfigurace

V administraci serveru na webu otevri sekci `Minecraft propojeni s webem` a zkopiruj hodnoty do `plugins/MCWebLink/config.yml`:

```yml
web-url: "https://example.com"
server-id: 1
api-key: "secret-key-from-web"
heartbeat-seconds: 60
prompt-unlinked: true
```

Po uprave konfigurace restartuj server nebo pouzij `/webcode reload` jako OP/admin.

## Build

```bash
cd minecraft-plugin
mvn package
```

Hotovy soubor bude `target/MCWebLink.jar`.
