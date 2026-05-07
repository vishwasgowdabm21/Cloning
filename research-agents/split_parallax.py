import os
from rembg import remove
from PIL import Image

# Grab a few distinct images from the Reddit scrape to create foreground cutouts
in_dir = "output/Epstein Deep Scrape/images/"
out_dir = "output/production/assets/cutouts/"
images_to_process = ["0a38e1b101.png", "36d2269a9b.png", "0784e401b4.jpg"]

for img_name in images_to_process:
    if not os.path.exists(os.path.join(in_dir, img_name)): continue
    try:
        input_image = Image.open(os.path.join(in_dir, img_name))
        output_image = remove(input_image)
        out_name = "cutout_" + img_name.split('.')[0] + ".png"
        output_image.save(os.path.join(out_dir, out_name))
        print(f"Created cutout: {out_name}")
    except Exception as e:
        print(f"Skip {img_name}: {e}")

