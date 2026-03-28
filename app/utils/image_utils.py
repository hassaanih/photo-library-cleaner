from PIL import Image


def load_image(path):
    return Image.open(path)


def resize_image(image, size=(800, 800)):
    return image.resize(size)
