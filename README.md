# pgprofil-vakt-ekstern

Liten ekstern oppetidssjekk (Render cron job, hvert 30. minutt). Bare lesende GET-forespørsler, aldri innlogging, aldri POST.
Resultatet skrives til en database via miljøvariabelen `DATABASE_URL`. Ingen hemmeligheter i koden.
