# 🔥 Tränings- & Hälsodashboard (iPhone · Apple Hälsa + Groq AI)

En helt kostnadsfri, privat tränings- och hälsodashboard byggd med **Streamlit**, **Supabase (PostgreSQL)**, **iPhone / Apple Hälsa** och **Groq AI (`llama-3.3-70b-versatile`)**.

---

## 📁 Projektstruktur

- `app.py` – Streamlit-applikation med 6 flikar (Översikt, Löpning med inbyggd GPX-import, Styrketräning, Sömnanalys, Du/Mål/AI-Coach, Statistik)
- `supabase_schema.sql` – SQL för tabellerna `workouts`, `strength_logs`, `sleep`, `recovery`, `body` och `goals`
- `requirements.txt` – Python-beroenden för Streamlit Community Cloud
- `.streamlit/config.toml` – Mörkt Strava/Apple Hälsa-tema
- `sync_strava.py` & `.github/workflows/strava_sync.yml` – Valfri Strava-synk (om du har Strava-abonnemang framöver)

---

## 📱 Så får du in all data från din iPhone (100 % gratis)

### Alternativ 1: Löppass med full GPS-karta, deltider, puls & PR (`.gpx`-import)
1. Exportera ditt löppass som **`.gpx`** från iPhone/Apple Watch (t.ex. direkt via appen **WorkOutDoors**, **HealthFit**, **RunGap**, eller Apple Hälsa-export).
2. Öppna fliken **🏃‍♂️ Löpning & Strava** i dashboarden och veckla ut **📲 Importera löppass från iPhone (GPX / Manuellt)**.
3. Släpp en eller flera `.gpx`-filer och klicka **Importera GPX-pass till Supabase**!
   - Appen räknar automatiskt ut distans, tid i rörelse, tempo, GAP-tempo, höjdmeter, 1 km-deltider, puls-/höjdgrafer, GPS-karta och dina PR (400 m – Halvmaraton) för fliken **📈 Statistik**.
   - Du kan också snabblogga löppass manuellt direkt i samma ruta.

### Alternativ 2: Helt automatisk iOS-genväg varje morgon (Sömn, Steg & Löppass)
Med appen **Genvägar (Shortcuts)** på iPhone kan du skicka sömn, steg, puls/HRV och träningspass automatiskt till Supabase REST API utan tredjepartsappar.

#### Förberedelse: Dina Supabase-uppgifter
- **Project URL:** `https://jtflphwokogvcrnejqja.supabase.co`
- **API-nyckel (`apikey` & `Authorization: Bearer ...`):** Din Supabase `service_role`-nyckel (finns i Supabase under *Settings → API Keys → Legacy* eller i din säkra anteckning).

#### Steg 1: Skapa genvägen "Synka Hälsa till Dashboard"
Öppna **Genvägar → `+` (Ny genväg)** och lägg till följande block:

1. **Datum** → *Aktuellt datum*.
2. **Justera datum** → *Subtrahera 1 dagar* från *Aktuellt datum* (`Igår`).
3. **Formatera datum** → Formatera `Igår` med eget format `yyyy-MM-dd`.

##### Del A: Steg & Återhämtning → `/rest/v1/recovery`
4. **Sök efter hälsoprov** *(Find Health Samples)*:
   - **Typ:** `Steg` *(Steps)*
   - **Startdatum:** `är på` → `Igår`
5. **Beräkna statistik** → `Summa` på hälsoproven.
6. *(Valfritt)* **Sök efter hälsoprov** för `Hjärtfrekvensvariation` *(HRV)* och `Vilopuls` (*Senaste* / *Medel*).
7. **Hämta innehåll i URL** *(Get Contents of URL)*:
   - **URL:** `https://jtflphwokogvcrnejqja.supabase.co/rest/v1/recovery?on_conflict=log_date`
   - **Metod:** `POST`
   - **Rubriker (Headers):**
     - `apikey`: `DIN_SUPABASE_KEY`
     - `Authorization`: `Bearer DIN_SUPABASE_KEY`
     - `Content-Type`: `application/json`
     - `Prefer`: `resolution=merge-duplicates`
   - **Begärandetext (JSON):**
     ```json
     {
       "log_date": "[Igår yyyy-MM-dd]",
       "steps": [Summa steg],
       "hrv_ms": [HRV eller null],
       "resting_hr": [Vilopuls eller null],
       "recovery_index": 80,
       "source": "apple_health"
     }
     ```

##### Del B: Sömn → `/rest/v1/sleep`
8. **Sök efter hälsoprov** *(Find Health Samples)*:
   - **Typ:** `Sömn` *(Sleep)*, **Startdatum:** `är under de senaste` `1 dagar`.
   - Räkna ut timmar (dela minuter med `60` via blocket **Beräkna**) för total sömn, samt gärna separat för `Djupsömn`, `REM` och `Bassömn`.
9. **Hämta innehåll i URL**:
   - **URL:** `https://jtflphwokogvcrnejqja.supabase.co/rest/v1/sleep?on_conflict=sleep_date`
   - **Metod:** `POST`
   - **Rubriker:** samma som ovan (`apikey`, `Authorization`, `Content-Type`, `Prefer: resolution=merge-duplicates`)
   - **Begärandetext (JSON):**
     ```json
     {
       "sleep_date": "[Dagens datum yyyy-MM-dd]",
       "total_hours": [Total sömn i timmar],
       "deep_hours": [Djupsömn i timmar],
       "rem_hours": [REM i timmar],
       "core_hours": [Bassömn i timmar],
       "sleep_score": 85,
       "resting_hr": [Vilopuls],
       "respiratory_rate": [Andningsfrekvens],
       "source": "apple_health"
     }
     ```

##### Del C (Valfritt): Skicka löppass direkt från Apple Hälsa → `/rest/v1/workouts`
10. **Sök efter träningspass** *(Find Workouts)* → filtrera på `Löpning` under de senaste `1` dagarna.
11. **Upprepa för varje objekt** (*Repeat with Each*) och skicka `POST` till:
    `https://jtflphwokogvcrnejqja.supabase.co/rest/v1/workouts?on_conflict=strava_id`
    med samma rubriker (`Prefer: resolution=merge-duplicates`) och JSON:
    ```json
    {
      "strava_id": [Startdatum formaterat som Unix-sekunder / unikt heltal],
      "name": "Löppass (Apple Watch)",
       "sport_type": "Run",
      "start_date": "[Startdatum ISO 8601]",
      "distance_m": [Distans i meter],
      "moving_time_s": [Varaktighet i sekunder],
      "elapsed_time_s": [Varaktighet i sekunder],
      "calories": [Aktiva kalorier]
    }
    ```

#### Steg 2: Automatisera varje morgon kl. 08:00
1. Öppna fliken **Automatisering** i appen **Genvägar**.
2. Tryck `+` → **Tid på dygnet** → **08:00**, **Dagligen**, **Kör omedelbart**.
3. Välj genvägen **Synka Hälsa till Dashboard**.

> 💡 **Tips:** Headern `Prefer: resolution=merge-duplicates` tillsammans med `?on_conflict=...` gör att inga dubbletter skapas om genvägen körs flera gånger.
