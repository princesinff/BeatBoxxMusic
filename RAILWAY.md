# Deploy BeatBoxxMusic on Railway

BeatBoxxMusic runs on Railway as a long-lived worker service. The repository includes `Dockerfile` and `railway.toml`; Railway will build the Docker image and start `python3 -m BeatBoxxMusic`.

## Required Railway variables

Add these in Railway **Service → Variables**. Do not commit a `.env` file or paste secrets into the repository:

- `API_ID`
- `API_HASH`
- `BOT_TOKEN`
- `OWNER_ID`
- `MONGO_DB_URI`
- `LOGGER_ID`
- `STRING_SESSION`
- `CHANNEL_ID=-1003885772282`
- `GROUP_ID=-1004411017568`
- `BOT_DISPLAY_NAME=BeatBoxxMusic`
- `START_IMG=https://files.catbox.moe/cteuxa.jpg`
- `SUPPORT_CHANNEL=https://t.me/CYBERSECURITY_ERA`
- `SUPPORT_CHAT=https://t.me/+TR-nE44OB6IxMTg1`

Optional variables such as `STRING_SESSION2`, `STRING_SESSION3`, `PLAYLIST_LIMIT`, `QUEUE_LIMIT`, `YT_PROXY`, and `POT_PROVIDER_URL` can be added when needed. Railway does not need a `PORT` variable because this is a Telegram worker, not an HTTP web service.

## Deploy steps

1. Push this repository to GitHub, or connect the repository directly in Railway.
2. Create a Railway project and choose **Deploy from GitHub Repo**.
3. Railway will detect `railway.toml` and use the Dockerfile.
4. Add the variables above in the service Variables section.
5. Deploy and check logs for `Bot started successfully`, `Assistant 1 started`, and `PyTgCalls client(s) started`.

The Docker ignore file excludes `.env`, Telegram session files, logs, caches, and downloads from the image context.
