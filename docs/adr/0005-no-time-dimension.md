# Leave time and temperature out of the snapshot

Timestamps and temperatures are validated and then dropped, which keeps the snapshot small. The cost is that trends by hour or day are impossible without changing the snapshot format and analyzing the source files again.
