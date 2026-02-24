from typing import List, Tuple, Optional, Union
import psycopg2
import numpy as np
from PIL import Image
import boto3
from botocore.exceptions import ClientError
import io
import os


class VectorDB:
    def __init__(self, db_url: str):
        self.db_url = db_url
        self.conn = None

    def connect(self):
        if self.conn is None:
            self.conn = psycopg2.connect(self.db_url)

    def init_table(self):
        """Создаёт таблицу и индекс для pgvector"""
        if self.conn is None:
            self.connect()
        cur = self.conn.cursor()
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS embeddings (
                id SERIAL PRIMARY KEY,
                embedding vector(1280) NOT NULL,
                image_url TEXT NOT NULL,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        cur.execute(
            """
            DO $$
            BEGIN
              IF NOT EXISTS (
                SELECT 1 FROM pg_indexes WHERE indexname = 'idx_embedding'
              ) THEN
                CREATE INDEX idx_embedding ON embeddings USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
              END IF;
            END
            $$;
            """
        )
        self.conn.commit()
        cur.close()

    def insert_image(self, embedding: np.ndarray, image_url: str) -> int:
        """Вставляет эмбеддинг и URL изображения, возвращает ID"""
        if self.conn is None:
            self.connect()
        cur = self.conn.cursor()
        emb_str = "[" + ",".join(map(str, embedding.tolist())) + "]"
        cur.execute(
            "INSERT INTO embeddings (embedding, image_url) VALUES (%s, %s) RETURNING id;",
            (emb_str, image_url),
        )
        inserted_id = cur.fetchone()[0]
        self.conn.commit()
        cur.close()
        return inserted_id

    def find_similar(self, query_embedding: np.ndarray, limit: int = 5) -> List[Tuple[int, float, str]]:
        """Ищет похожие эмбеддинги, возвращает (id, distance, image_url)"""
        if self.conn is None:
            self.connect()
        cur = self.conn.cursor()
        emb_str = "[" + ",".join(map(str, query_embedding.tolist())) + "]"
        cur.execute(
            "SELECT id, embedding <-> %s as distance, image_url FROM embeddings ORDER BY distance LIMIT %s;",
            (emb_str, limit),
        )
        rows = cur.fetchall()
        cur.close()
        return rows

    def count(self) -> int:
        """Возвращает количество записей в БД"""
        if self.conn is None:
            self.connect()
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM embeddings;")
        count = cur.fetchone()[0]
        cur.close()
        return count

    def close(self):
        if self.conn:
            self.conn.close()
            self.conn = None


class S3Storage:
    def __init__(self, endpoint: str, access_key: str, secret_key: str, bucket: str):
        """
        Инициализация S3-клиента (совместим с MinIO)
        """
        self.endpoint = endpoint
        self.bucket = bucket
        self.client = boto3.client(
            's3',
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            use_ssl=False
        )

    def ensure_bucket_exists(self):
        """Проверяет существование бакета, создаёт если нужно"""
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError:
            self.client.create_bucket(Bucket=self.bucket)

    def upload_image(self, image_file, object_name: str) -> str:
        """
        Загружает изображение в S3
        Returns:
            str: URL загруженного объекта
        """
        if isinstance(image_file, str):
            with open(image_file, 'rb') as f:
                self.client.upload_fileobj(f, self.bucket, object_name)
        else:
            self.client.upload_fileobj(image_file, self.bucket, object_name)

        return f"{self.endpoint}/{self.bucket}/{object_name}"

    def download_image(self, object_name: str) -> Image.Image:
        """Скачивает изображение из S3"""
        response = self.client.get_object(Bucket=self.bucket, Key=object_name)
        image_data = response['Body'].read()
        return Image.open(io.BytesIO(image_data))

    def list_images(self, prefix: str = "") -> List[str]:
        """Список объектов в S3 по префиксу"""
        response = self.client.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
        if 'Contents' not in response:
            return []
        return [obj['Key'] for obj in response['Contents']]

    def get_url(self, object_name: str) -> str:
        """Возвращает прямой URL объекта"""
        return f"{self.endpoint}/{self.bucket}/{object_name}"