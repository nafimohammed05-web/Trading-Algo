# Real-DXY reference check (spec 17.2): record

Decision 2026-12-11 (owner): accept the WEEKLY return-correlation check as satisfying "return correlation >= 0.99". The spec does not fix the frequency; this is an owner interpretation, recorded here and in `data/store/manifest.json` (`dxy.real_dxy_check`).

| Comparison (synthetic vs MarketWatch/ICE DXY, 2021-11 to 2024-12) | n | corr |
|---|---|---|
| Weekly (Fri-Fri), raw | 165 | 0.9945 |
| Weekly, stale reference rows dropped | 165 | 0.9960 |
| Daily, last M1 close at/before 17:00 NY, raw | 822 | 0.9584 |
| Daily, stale reference rows dropped | 784 | 0.9748 |
| Daily, 16:59 NY bar | 248 | 0.9878 |
| Daily, midnight NY alignment | 823 | 0.883 |

Daily returns do not reach 0.99; the shortfall is attributed (not proven) to the close-time offset between the sources and to isolated reference glitches. Stand-in check against Fed H.10 is unchanged (0.9989). The owner may obtain a Bloomberg export and re-test.
