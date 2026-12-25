from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from config.image_utils import save_image_file


@extend_schema_field(OpenApiTypes.BINARY)
class BinaryFileField(serializers.FileField):
    pass


class ImageUploadSerializer(serializers.Serializer):
    file = BinaryFileField()


class ImageUploadView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        request={"multipart/form-data": ImageUploadSerializer},
        responses={201: None},
    )
    def post(self, request):
        file_obj = request.FILES.get("file")
        if not file_obj:
            return Response({"error": "Файл не передан"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            name, data = save_image_file(file_obj)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        saved_path = default_storage.save(f"uploads/{name}", ContentFile(data))
        media_path = f"/media/{saved_path}"
        url = request.build_absolute_uri(media_path)
        return Response(
            {"path": media_path, "url": url},
            status=status.HTTP_201_CREATED,
        )