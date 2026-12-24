from django.conf import settings
from django.db import models
from django.utils import timezone
import uuid
from django.db.models import Q

class Friendship(models.Model):
    """Модель для управления списком друзей и заявками в друзья"""

    class Status(models.TextChoices):
        PENDING = "pending", "В ожидании"
        ACCEPTED = "accepted", "Друзья"

    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="friendship_requests_sent",
        verbose_name="Инициатор",
    )
    to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="friendship_requests_received",
        verbose_name="Получатель",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Статус",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата создания")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Дата обновления")
    room_name = models.CharField(
        max_length=100, unique=True, blank=True, verbose_name="Комната для звонка"
    )

    def save(self, *args, **kwargs):
        if not self.room_name:
            # Генерируем уникальное имя комнаты при создании связи
            self.room_name = f"room_{uuid.uuid4().hex[:16]}"
        super().save(*args, **kwargs)

    class Meta:
        unique_together = ("from_user", "to_user")
        verbose_name = "Дружба / Заявка"
        verbose_name_plural = "Список друзей и заявок"

    def __str__(self):
        return f"{self.from_user} -> {self.to_user} ({self.get_status_display()})"


class CallHistory(models.Model):
    """Модель для хранения истории видеозвонков"""

    class CallStatus(models.TextChoices):
        COMPLETED = "completed", "Завершен"
        MISSED = "missed", "Пропущен"

    caller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calls_initiated",
        verbose_name="Кто звонил",
    )
    callee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calls_received",
        verbose_name="Кому звонили",
    )
    room_name = models.CharField(
        max_length=100, blank=True, verbose_name="Название комнаты"
    )
    start_time = models.DateTimeField(auto_now_add=True, verbose_name="Время начала")
    end_time = models.DateTimeField(
        null=True, blank=True, verbose_name="Время окончания"
    )
    status = models.CharField(
        max_length=20,
        choices=CallStatus.choices,
        default=CallStatus.COMPLETED,
        verbose_name="Статус звонка",
    )
    @classmethod
    def create_with_limit(cls, caller, callee, room_name, limit=10):
        """
        Создаёт запись (по умолчанию «пропущен») и оставляет у каждого
        участника только последние limit звонков
        """
        call = cls.objects.create(
            caller=caller,
            callee=callee,
            room_name=room_name,
            status=cls.CallStatus.MISSED,
        )
        for user in (caller, callee):
            if user is None:
                continue
            user_calls = cls.objects.filter(Q(caller=user) | Q(callee=user))
            keep_ids = list(
                user_calls.order_by("-start_time").values_list("pk", flat=True)[:limit]
            )
            user_calls.exclude(pk__in=keep_ids).delete()
        return call

    @property
    def formatted_time(self):
        """Сегодня / Вчера / дата"""
        call_date = timezone.localtime(self.start_time).date()  # дата звонка в местном часовом поясе
        today = timezone.localdate()  # сегодняшняя дата в местном часовом поясе
        days_ago = (today - call_date).days  # сколько дней назад был звонок

        if days_ago == 0:
            return "Сегодня"
        if days_ago == 1:
            return "Вчера"
        return call_date.strftime("%d.%m.%Y")

    class Meta:
        verbose_name = "История звонка"
        verbose_name_plural = "История звонков"
        ordering = ["-start_time"]

    def __str__(self):
        caller_name = self.caller.username if self.caller else "Неизвестно"
        callee_name = self.callee.username if self.callee else "Неизвестно"
        return f"Звонок: {caller_name} ➔ {callee_name} ({self.get_status_display()})"

    @property
    def duration_seconds(self):
        """Возвращает длительность звонка в секундах только для завершённых звонков с end_time"""
        if self.status != self.CallStatus.COMPLETED or not self.end_time:
            return None
        seconds = int((self.end_time - self.start_time).total_seconds())
        return max(0, seconds)

    @property
    def formatted_duration(self):
        """Форматирует длительность в MM:SS или H:MM:SS для вывода в шаблоне"""
        total = self.duration_seconds
        if total is None:
            return None
        minutes, seconds = divmod(total, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours}:{minutes:02d}:{seconds:02d}"
        return f"{minutes}:{seconds:02d}"


class PushSubscription(models.Model):
    """Модель подписок для уведомлений"""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="push_subscriptions",
        verbose_name="Пользователь",
    )
    endpoint = models.TextField(unique=True, verbose_name="Адрес подписки")
    p256dh = models.CharField(max_length=255, verbose_name="Ключ p256dh")
    auth = models.CharField(max_length=255, verbose_name="Ключ auth")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создана")

    class Meta:
        verbose_name = "Push-подписка"
        verbose_name_plural = "Push-подписки"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} — {self.endpoint[:40]}…"
