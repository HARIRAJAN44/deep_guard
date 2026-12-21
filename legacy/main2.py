import os
import numpy as np
from tensorflow.keras.models import load_model
import cv2
import tkinter as tk
from tkinter import filedialog
from tkinter import ttk
from PIL import Image, ImageTk
import uuid

# ✅ Load trained models
MODEL_PATHS = {
    "Color Mismatch": "model_train/color_mismatch_model.h5",
    "Face Shape": "model_train/face_shape_model.h5",
    "Texture Analysis": "model_train/texture_analysis_model.h5",
    "Eye Blink": "model_train/eye_blink_model.h5",
    "Glitch Detection": "model_train/artifact_model.h5"
}

models = {name: load_model(path) for name, path in MODEL_PATHS.items()}
print("✅ All models loaded successfully!")

# ✅ Preprocess image
def preprocess_image(img_path):
    img = cv2.imread(img_path)
    img = cv2.resize(img, (224, 224))
    img = img / 255.0
    img = np.expand_dims(img, axis=0)
    return img

# Apply the same models to camera and file inputs.
def predict_image(img_path):
    img = preprocess_image(img_path)
    predictions = {}

    for model_name, model in models.items():
        pred = model.predict(img)[0][0]
        predictions[model_name] = "Real" if pred > 0.5 else "Fake"

    real_votes = sum(1 for result in predictions.values() if result == "Real")
    fake_votes = len(predictions) - real_votes
    final_result = "Fake" if fake_votes > real_votes else "Real"
    return predictions, final_result

# ✅ GUI Class
class DeepfakeDetectorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("🎯 Deepfake Detector")
        self.root.geometry("600x600")
        self.root.configure(bg="#1f1f1f")

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TButton", font=("Arial", 12), padding=6, background="#3a3a3a", foreground="white")
        style.map("TButton", background=[("active", "#5e5e5e")])
        style.configure("TLabel", background="#1f1f1f", foreground="white", font=("Arial", 12))

        ttk.Label(root, text="🎯 Deepfake Detection System", font=("Arial", 20, "bold"), foreground="#00ffcc", background="#1f1f1f").pack(pady=10)

        self.image_label = ttk.Label(root, text="🖼️ No Image Selected")
        self.image_label.pack(pady=10)

        button_frame = tk.Frame(root, bg="#1f1f1f")
        button_frame.pack(pady=5)

        ttk.Button(button_frame, text="📁 Select Image", command=self.select_image).grid(row=0, column=0, padx=10)
        ttk.Button(button_frame, text="📸 Take Picture", command=self.take_picture).grid(row=0, column=1, padx=10)
        ttk.Button(button_frame, text="🔍 Predict", command=self.predict).grid(row=0, column=2, padx=10)

        self.result_label = ttk.Label(root, text="", font=("Arial", 14))
        self.result_label.pack(pady=20)

        self.image_path = None

    def select_image(self):
        file_path = filedialog.askopenfilename(title="Select an Image", filetypes=[("Image Files", "*.jpg *.png *.jpeg")])
        if file_path:
            self.image_path = file_path
            self.display_image(file_path)

    def take_picture(self):
        cap = cv2.VideoCapture(0)
        ret, frame = cap.read()
        if ret:
            filename = f"captured_{uuid.uuid4().hex}.jpg"
            file_path = os.path.join("captured_images", filename)
            os.makedirs("captured_images", exist_ok=True)
            if not cv2.imwrite(file_path, frame):
                cap.release()
                self.result_label.config(text="Camera capture failed", foreground="red")
                return
            self.image_path = file_path
            self.display_image(file_path)
        cap.release()
        cv2.destroyAllWindows()

    def display_image(self, file_path):
        img = Image.open(file_path)
        img = img.resize((250, 250))
        img = ImageTk.PhotoImage(img)
        self.image_label.config(image=img)
        self.image_label.image = img
        self.image_label.config(text="")

    def predict(self):
        if not self.image_path:
            self.result_label.config(text="❌ No image selected. Please select or capture one!", foreground="red")
            return

        predictions, final_result = predict_image(self.image_path)
        result_text = "\n".join([f"{model}: ✅ {result}" for model, result in predictions.items()])
        result_text += f"\n\n🟢 Final Verdict: ✅ {final_result}"

        color = "green" if final_result == "Real" else "red"
        self.result_label.config(text=result_text, foreground=color)

# ✅ Run App
if __name__ == "__main__":
    root = tk.Tk()
    app = DeepfakeDetectorApp(root)
    root.mainloop()