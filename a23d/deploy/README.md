# Deploy Notes

## Existing control VM

This workspace is prewired to deploy onto:

- host: `20.238.50.144`
- user: `clawadmin`
- app dir: `/opt/telegram-media-operator`

## Go live

1. Fill `.env`
2. Preferred: deploy over Azure run-command

```bash
chmod +x deploy/deploy_via_az_run_command.sh
./deploy/deploy_via_az_run_command.sh
```

3. SSH-based fallback:

```bash
chmod +x deploy/deploy_to_renderer.sh
./deploy/deploy_to_renderer.sh
```

## Service checks

```bash
ssh -i ~/.ssh/akshaye-vps clawadmin@20.238.50.144 'sudo systemctl status telegram-media-operator --no-pager'
ssh -i ~/.ssh/akshaye-vps clawadmin@20.238.50.144 'journalctl -u telegram-media-operator -n 100 --no-pager'
```

## GPU workers

The current bot can point to remote worker URLs with:

- `COMFYUI_IMAGE_URL`
- `COMFYUI_VIDEO_URL`

If those are blank, the bot stays in dry-run mode.
