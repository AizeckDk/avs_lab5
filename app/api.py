from flask import Flask, request, jsonify
import os
from ml_utils import embed_image
from db_utils import VectorDB, S3Storage
import uuid

app = Flask(__name__)

# Подключение к БД
DB_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@db:5432/vectors")
db = VectorDB(DB_URL)
db.connect()
db.init_table()

# Подключение к S3
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://minio:9000")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "minioadmin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "minioadmin")
S3_BUCKET = os.getenv("S3_BUCKET", "cat-images")

storage = S3Storage(S3_ENDPOINT, S3_ACCESS_KEY, S3_SECRET_KEY, S3_BUCKET)
storage.ensure_bucket_exists()


@app.route("/upload", methods=["POST"])
def upload():
    """Загружает изображение, сохраняет в S3 и эмбеддинг в БД"""
    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "Empty filename"}), 400

    # Генерируем уникальное имя
    ext = file.filename.split('.')[-1]
    object_name = f"cats/{uuid.uuid4()}.{ext}"

    # Загружаем в S3
    url = storage.upload_image(file.stream, object_name)

    # Считаем эмбеддинг
    file.stream.seek(0)  # возвращаем указатель в начало
    emb = embed_image(file.stream)

    # Сохраняем в БД
    inserted_id = db.insert_image(emb, url)

    return jsonify({
        "id": inserted_id,
        "url": url,
        "message": "Uploaded successfully"
    }), 200


@app.route("/similar", methods=["POST"])
def similar():
    """Принимает изображение, возвращает похожие"""
    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files['file']
    emb = embed_image(file.stream)

    # Ищем похожие в БД
    similar = db.find_similar(emb, limit=5)

    results = []
    for row in similar:
        results.append({
            "id": row[0],
            "distance": float(row[1]),
            "image_url": row[2]
        })

    return jsonify(results), 200


@app.route("/stats", methods=["GET"])
def stats():
    """Статистика по БД"""
    total = db.count()
    return jsonify({"total": total}), 200


@app.route("/init-status", methods=["GET"])
def init_status():
    """Прогресс инициализации датасета"""
    # Заглушка, так как инициализация не требуется
    return jsonify({"is_running": False, "total": 0, "processed": 0, "failed": 0}), 200


if __name__ == '__main__':
    port = int(os.getenv("API_PORT", 5000))
    app.run(host='0.0.0.0', port=port)