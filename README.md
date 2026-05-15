# Pokemon Telegram Bot

Bot Telegram in Python per gruppi: spawn e cattura Pokemon, quiz, palestra, raid, economia, team, Pokedex e classifiche.

## Gameplay

- `/catch nome`: cattura o indovina il Pokemon attivo. Le ricompense crescono con rarita' e potenza.
- `/daily`: ritira un bonus giornaliero, con extra per collezione e team.
- `/pokemon nome`: mostra scheda, tipo, regione, rarita', potenza e possessori.
- `/pokedex`: sfoglia la tua collezione e mostra il codice da usare in inline.
- `/shop`: compra pacchetti Pokemon.
- `/quiz`, `/gym`, `/raid`, `/joinraid`: attivita' per guadagnare monete e usare la collezione.

Le catture mantengono una serie personale: ogni 5 catture corrette aggiungono un bonus extra.

## Ricerca inline

- `@NomeBot pikachu`: mostra Pikachu come scheda globale, con descrizione e allenatori che lo possiedono.
- `@NomeBot 123456`: se il numero e' un codice Pokedex, mostra solo i Pokemon catturati da quell'utente.
- Dal comando `/pokedex`, il pulsante `[🌐 Inline]` apre direttamente la ricerca con il tuo codice Pokedex.

## Setup

1. Crea un ambiente virtuale:

```bash
python -m venv venv
./venv/bin/pip install -r requirements.txt
```

2. Crea `.env` partendo da `.env.example` e imposta `BOT_TOKEN`.

3. Avvia il bot:

```bash
./venv/bin/python bot.py
```

## Note operative

- Il bot usa `pokemon.db` come database SQLite locale.
- La cache dei Pokemon viene popolata tramite PokeAPI.
- `BOT_OWNER_ID` e' consigliato per limitare il comando `/restart`.
