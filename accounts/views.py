from django.contrib.auth import authenticate, login, logout
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import LoginSerializer, RegisterSerializer, UserSerializer


class RegisterView(generics.CreateAPIView):
    permission_classes = [AllowAny]  # noqa: RUF012
    serializer_class = RegisterSerializer

class LoginView(APIView):
    permission_classes = [AllowAny]  # noqa: RUF012
    serializer_class = LoginSerializer

    def post(self, request):
        email = request.data.get('email')
        password = request.data.get('password')
        user = authenticate(request, email=email, password=password)
        
        if user is not None:
            if user.is_active:
                login(request, user)
                return Response({"message": "Успешный вход"}, status=status.HTTP_200_OK)
            return Response({"error": "Пользователь заблокирован"}, status=status.HTTP_403_FORBIDDEN)
        return Response({"error": "Неверный email или пароль"}, status=status.HTTP_401_UNAUTHORIZED)

class LogoutView(APIView):
    permission_classes = [IsAuthenticated]  # noqa: RUF012

    def post(self, request):
        logout(request)
        return Response({"message": "Успешный выход"}, status=status.HTTP_200_OK)

class UserProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]  # noqa: RUF012
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user