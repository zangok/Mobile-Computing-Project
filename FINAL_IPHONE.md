# Final iPhone replay

The offline work is complete. Both selected models passed held-out Set8 quality. Five repeated server timing runs per model gave medians across runs of 59.14 ms for B1, 39.18 ms for N, and 37.69 ms for A. Final paired phone measurements determine the effect on delivered frames and preview delay.

## Start the N comparison

Keep the laptop plugged in and the iPhone on the same Wi-Fi. From the project root run the command below and leave its terminal open.

```powershell
& .\.venv\Scripts\python.exe -B .\final_preview.py n-01
```

The launcher verifies the frozen model and replay hashes, finds the laptop's Wi-Fi address, and reuses or creates a valid preview certificate. It warms both models, then serves the HTTPS replay page and a public certificate download endpoint. Wait for the HTTPS listener message before opening the printed links. Use `--address` if the laptop has multiple networks and automatic selection chooses the wrong interface.

## Install the current certificate

Open the printed certificate URL in iPhone Safari and allow the download. Open Settings, tap Profile Downloaded, and install the certificate profile. Then go to Settings > General > About > Certificate Trust Settings and enable full trust for the newly downloaded 6301 Preview Test CA. The certificate is valid for this laptop preview service. [Apple installation instructions](https://support.apple.com/en-us/102400), [Apple certificate trust instructions](https://support.apple.com/en-us/102390)

Open the printed HTTPS replay URL in Safari. The public certificate download listener exposes the public CA certificate. The server private key stays in the ignored local TLS directory.

## Collect five pairs

Select 5 sets and tap Start paired replays. Leave Safari in the foreground and keep the phone awake until Batch complete. The batch runs ten pinned 75-second replays, alternating B1 and N and reversing their order between pairs. Each final score uses the 60-second interval after a 10-second warm-up. Allow about 13 to 15 minutes per batch including connection setup. Every completed run is saved on the laptop. A normal completion has 10 of 10 runs scored.

The server enforces five pairs for final collection, 30 fps input and output, the VP8 codec, and the fixed replay. Source hashes and the actual model label are logged for every session. The browser labels each trial with B1 or the selected candidate. Saved batch JSON and CSV files are placed beside the event log under `runs/final-preview/<candidate>/<timestamp>/batches/`. If a batch stops, retain its saved partial data before collecting a new complete batch.

Verbose server logs are written to `server.log` beside the event log. Leave the terminal free of text selections while the service runs. If an older launch stops responding after terminal text is selected, press Esc and return to Safari. The initial N collection recovered this way after its first replay had already been saved, and then advanced to run 2.

## Collect A with the same procedure

After N reports Batch complete, stop the laptop server with Ctrl+C. Start A using the command below, reload the same Safari page, and run another five-pair batch. A valid existing certificate is reused.

```powershell
& .\.venv\Scripts\python.exe -B .\final_preview.py a-01
```

Compare each candidate with B1 within its own paired batch. Record the iPhone model and iOS version, network conditions, power mode, codec, frame delivery, and p95 preview delay. Report the original targets of at least 97% delivery and at most 200 ms p95. The offline timing gain and observed preview gain are reported separately.
