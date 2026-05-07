# Cloud Migration & Authorization Plan

## 1. The Voiceover Update (AI33 Pro)
If your voiceovers are completely free via AI33 Pro and you are providing the audio files manually for now, that drastically simplifies the Azure requirements! We don't need to host a heavy Kokoro/XTTS server on Azure anymore. 
- You drop the `narration.mp3` into the folder.
- Azure is now *purely* a Visual B-Roll Generator (Diffusion) and an editing/rendering powerhouse. 
- This easily pushes your runway well past **2,500+ videos**.

---

## 2. Moving ClawBot Away From the Failing VPS
*Should we move ClawBot to GCP?* **Absolutely, 100%.**
Looking at our recent logs, your current VPS has been struggling with OpenClaw gateway connection issues and WhatsApp/Telegram binding errors. 

Because you have ₹30,000 INR in GCP, we should move the **ClawBot "Brain"** (the 24/7 Telegram/Discord listener that receives your commands) to **Google Cloud Compute Engine (GCE) or Cloud Run**. 
- **Why?** Google's global network is infinitely more stable than a standard VPS. We can set up a small, always-on "E2-micro" instance (which is basically free tier) to run the `picasso_bot.py` or OpenClaw gateway. 
- When it hears a command to start a video, it will trigger the heavy Azure servers. It's the perfect place to move the struggling VPS workload.

---

## 3. How to Give Me Authorization to GCP & Azure
Because I am an AI running directly in your Mac's terminal, you don't need to give me weird API keys over chat. The safest and most professional way to give me access is to authenticate your Mac itself using the official Cloud CLIs. 

Once your Mac is logged in, any Python script or command I run locally will magically inherit your permissions safely.

### Step 1: Authorize Azure
Run these commands in your Mac terminal (or I can run them for you):
1. Install the Azure CLI:
   ```bash
   brew update && brew install azure-cli
   ```
2. Log in to your account:
   ```bash
   az login
   ```
   *(This will pop open your browser. Just click your Azure account to log in.)*

### Step 2: Authorize Google Cloud (GCP)
1. Install the Google Cloud SDK:
   ```bash
   brew install --cask google-cloud-sdk
   ```
2. Log in and set up local application credentials (so my Python scripts can talk to GCP):
   ```bash
   gcloud auth application-default login
   ```
   *(This also opens a browser to click your Google account.)*
3. Set your GCP Project ID (replace `YOUR_PROJECT_ID` with the actual ID from your Google Cloud console):
   ```bash
   gcloud config set project YOUR_PROJECT_ID
   ```

### What happens after you do this?
Once you run those two `login` commands, I will officially have the keys to the kingdom. I will be able to write scripts that deploy your new stable ClawBot VPS on Google Cloud, create Azure rendering servers, and move your files to cloud storage automatically.

**Would you like me to start executing the `brew install` commands for Azure and GCP right now to get the ball rolling?**
