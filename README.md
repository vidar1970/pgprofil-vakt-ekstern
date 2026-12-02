# pgprofil-vakt-ekstern

Liten ekstern oppetidssjekk for PG Profil. Kjører som Render cron job (Frankfurt) hvert 30. minutt.

- Bare lesende GET. Aldri innlogging, aldri POST. UA: `PGProfilVakt-ekstern/1.0`, timeout 20 s, ett nytt forsøk etter 30 s.
- Sjekker pgprofil.no, pgprofilwebshop.no (+ /locked_index), og produktassistentens /helse og /widget.js.
- Resultatet skrives til tabellen `ekstern_helsesjekk` i Neon (prosjekt pgprofil-besokshistorikk).
- `DATABASE_URL` settes kun som miljøvariabel på Render (rolle `vakt_skriv`, kun INSERT/SELECT/DELETE på tabellen). Ingen hemmeligheter i kode.

Tabell:
```sql
create table ekstern_helsesjekk (
  id bigserial primary key, run_id text not null, tidspunkt timestamptz not null default now(),
  sjekk text not null, url text not null, ok boolean not null, status int, ms int, forsok int, detalj text);
```
