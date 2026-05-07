# 🖐️ ClawBot Handover: Google Cloud Renderer (GCP)
This project is mid-transition to a **Cloud-First Architecture** inspired by the [Helios Engine](https://github.com/BintzGavin/helios). 

## 🔋 Current Status
- **GCP Authentication:** Pre-configured in `.gcloud_config`.
- **Project ID:** `cogent-genre-488914-u2`.
- **GCS Bucket:** `gs://cogent-genre-488914-u2-renders/` (for final outputs).
- **Core Strategy:** Stop rendering on the local Mac/PC. Instead, build a Docker image (`Dockerfile.render`) and run it as a **Cloud Run Job**.

## 🚀 How to Resume (Instructions for the Gaming PC Agent)
1. **Set up GCP Access:**
   ```bash
   export CLOUDSDK_CONFIG="/Users/akshaye/Documents/Claw Bot/.gcloud_config"
   gcloud config list  # Should show cogent-genre-488914-u2
   ```
2. **Sync the Code:**
   The latest code changes (Dockerfiles, Cloud Build configs) are in this directory. 
3. **Execute the Render in Cloud:**
   ```bash
   gcloud run jobs execute iran-render-job --region=us-central1
   ```
4. **Monitor Real-time Logs:**
   ```bash
   gcloud logging read 'resource.type="cloud_run_job" AND resource.labels.job_name="iran-render-job"' --limit=50 --format="value(textPayload)"
   ```

## ☀️ The Helios Vision (V2)
We are moving away from Remotion's frame-simulated model. We want to build a **Native Browser Renderer** using:
- **Chrome DevTools Protocol (CDP)** virtual time control.
- **WebCodecs** for GPU-accelerated encoding directly from Canvas/DOM.
- **Vanilla HTML/CSS/GSAP** instead of React-specific hooks.
