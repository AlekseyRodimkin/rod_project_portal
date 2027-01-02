import uuid

from django.db.models import Q
from django.db.models.functions import Greatest, Least
from django.conf import settings
from django.db import models
from django.utils import timezone


class FriendshipQuerySet(models.QuerySet):
    """
    Фильтры для связей дружбы. Их можно объединять в цепочку:
    Friendship.objects.for_user(user).accepted()
    """

    def for_user(self, user):
        """Связи, где пользователь инициатор или получатель (в любом статусе)."""
        return self.filter(Q(from_user=user) | Q(to_user=user))

    def accepted(self):
        """Только подтверждённые связи."""
        return self.filter(status=Friendship.Status.ACCEPTED)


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

    objects = FriendshipQuerySet.as_manager()

    class Meta:
        unique_together = ("from_user", "to_user")
        constraints = [
            models.UniqueConstraint(
                Least("from_user", "to_user"),
                Greatest("from_user", "to_user"),
                name="unique_friendship_pair",
            )
        ]
        verbose_name = "Дружба / Заявка"
        verbose_name_plural = "Список друзей и заявок"

    def __str__(self):
        return f"{self.from_user} -> {self.to_user} ({self.get_status_display()})"

    def save(self, *args, **kwargs):
        """При первом сохранении генерирует уникальное имя комнаты."""
        if not self.room_name:
            self.room_name = f"room_{uuid.uuid4().hex[:16]}"
        super().save(*args, **kwargs)

    def peer_of(self, user):
        """Возвращает второго участника связи."""
        return self.to_user if self.from_user_id == user.pk else self.from_user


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
        Создаёт запись (по умолчанию «пропущен») и удаляет старые звонки.
        Запись удаляется, только если она не входит в последние limit звонков
        ни у одного из двух участников.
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
            for old in list(cls._history(user.pk)[limit:]):
                other_id = old.callee_id if old.caller_id == user.pk else old.caller_id
                if other_id is not None:
                    recent = cls._history(other_id)[:limit]
                    if old.pk in [c.pk for c in recent]:
                        continue
                old.delete()
        return call

    @classmethod
    def _history(cls, user_id):
        """Звонки пользователя, от новых к старым."""
        return cls.objects.filter(
            Q(caller_id=user_id) | Q(callee_id=user_id)
        ).order_by("-start_time", "-pk")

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
