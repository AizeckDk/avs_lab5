import gradio as gr
import requests
from PIL import Image
import io
import os

API_URL = os.getenv("API_URL", "http://api:5000")
UI_PORT = int(os.getenv("UI_PORT", 7860))


def upload_and_search(image):
    """Загружает изображение и ищет похожие"""
    if image is None:
        return None, "Ошибка: выберите изображение"

    # Сохраняем в байтовый поток
    img_bytes = io.BytesIO()
    image.save(img_bytes, format='JPEG')
    img_bytes.seek(0)

    # Отправляем на загрузку
    files = {'file': ('cat.jpg', img_bytes, 'image/jpeg')}
    upload_response = requests.post(f"{API_URL}/upload", files=files)

    if upload_response.status_code != 200:
        return None, f"Ошибка загрузки: {upload_response.text}"

    upload_data = upload_response.json()

    # Ищем похожие
    img_bytes.seek(0)
    files = {'file': ('cat.jpg', img_bytes, 'image/jpeg')}
    similar_response = requests.post(f"{API_URL}/similar", files=files)

    if similar_response.status_code != 200:
        return None, f"Ошибка поиска: {similar_response.text}"

    similar_data = similar_response.json()

    # Загружаем похожие изображения
    similar_images = []
    for item in similar_data:
        img_response = requests.get(item['image_url'])
        if img_response.status_code == 200:
            img = Image.open(io.BytesIO(img_response.content))
            similar_images.append(img)

    return similar_images, f"Загружено: {upload_data['message']}"


# Создаем интерфейс
with gr.Blocks(title="Поиск похожих котиков") as demo:
    gr.Markdown("# Поиск похожих котиков")
    gr.Markdown("Загрузите фото котика, и найдём похожих")

    with gr.Row():
        with gr.Column():
            input_image = gr.Image(type="pil", label="Ваш котик")
            upload_btn = gr.Button("Найти похожих")

        with gr.Column():
            output_gallery = gr.Gallery(label="Похожие котики")
            status_text = gr.Textbox(label="Статус", interactive=False)

    upload_btn.click(
        fn=upload_and_search,
        inputs=input_image,
        outputs=[output_gallery, status_text]
    )

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=UI_PORT)