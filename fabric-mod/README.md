# MCWebLink Fabric

Server-side Fabric mod pro propojeni Minecraft hrace s webovym uctem a pocitani playtime.

## Kompatibilita

- Loader: Fabric
- Minecraft: 26.2
- Java: 25+
- Fabric Loader: 0.19.3+
- Fabric API: build pro 26.2

## Pouziti

Po prvnim spusteni se vytvori konfigurace:

```text
config/mcweblink.properties
```

Vypln hodnoty z webove administrace serveru:

```properties
web-url=http://localhost:5000
server-id=1
api-key=paste-key-from-web-admin
heartbeat-seconds=60
prompt-unlinked=true
```

Hrac ve hre pouzije:

```text
/webcode
```

Vytvoreny kod zada na webu v dashboardu.
