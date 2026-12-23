from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer


class GoogleAuthSerializer(serializers.Serializer):
    code = serializers.CharField()


class UserTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        data.update(
            {
                'id': self.user.id,
                'email': self.user.email,
                'username': self.user.username,
                'role': self.user.role,
            }
        )
        return data