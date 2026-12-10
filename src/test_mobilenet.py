
import tensorflow as tf
from tensorflow.keras.applications import MobileNetV2

print("TensorFlow version:", tf.__version__)

# Load MobileNetV2 with pretrained ImageNet weights
model = MobileNetV2(
    weights="imagenet",
    include_top=False,
    input_shape=(224, 224, 3)
)

# Display the model architecture
model.summary()

print("\nMobileNetV2 loaded successfully!")
print("Total parameters:", model.count_params())
