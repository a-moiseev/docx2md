from sqladmin import ModelView
from sqladmin.filters import AllUniqueStringValuesFilter, BooleanFilter, OperationColumnFilter

from app.models import Conversion


def _ms(m, attr):
    v = getattr(m, attr)
    return None if v is None else f"{v / 1000:.1f} с"


class ConversionAdmin(ModelView, model=Conversion):
    name = "Запрос"
    name_plural = "Журнал запросов"
    icon = "fa-solid fa-list"
    can_create = can_edit = can_delete = False  # the journal is read-only
    page_size = 50
    column_default_sort = ("created_at", True)
    column_list = [
        Conversion.created_at,
        Conversion.client,
        Conversion.file,
        Conversion.status,
        Conversion.duration_ms,
        Conversion.model,
        Conversion.images,
        Conversion.input_tokens,
        Conversion.output_tokens,
        Conversion.error,
    ]
    column_details_exclude_list = [Conversion.id]
    column_searchable_list = [Conversion.file, Conversion.request_id, Conversion.error]
    column_sortable_list = [
        Conversion.created_at,
        Conversion.duration_ms,
        Conversion.status,
        Conversion.input_tokens,
        Conversion.images,
    ]
    column_filters = [
        AllUniqueStringValuesFilter(Conversion.client, title="Клиент"),
        OperationColumnFilter(Conversion.status, title="Статус"),
        AllUniqueStringValuesFilter(Conversion.model, title="Модель"),
        BooleanFilter(Conversion.describe_images, title="Описание картинок"),
    ]
    column_labels = {
        Conversion.created_at: "Время",
        Conversion.request_id: "Request ID",
        Conversion.client: "Клиент",
        Conversion.file: "Файл",
        Conversion.size_kb: "Размер, КБ",
        Conversion.status: "Статус",
        Conversion.error: "Ошибка",
        Conversion.duration_ms: "Всего",
        Conversion.convert_ms: "Конвертация",
        Conversion.describe_ms: "Описание картинок",
        Conversion.describe_images: "Описывать картинки",
        Conversion.provider: "Провайдер",
        Conversion.model: "Модель",
        Conversion.prompt_version: "Промпт",
        Conversion.images: "Картинок",
        Conversion.described: "Описано",
        Conversion.failed: "Не удалось",
        Conversion.input_tokens: "Токенов вход",
        Conversion.output_tokens: "Токенов выход",
        Conversion.md_chars: "Символов md",
        Conversion.warnings: "Предупреждения",
    }
    column_formatters = {
        Conversion.created_at: lambda m, a: f"{m.created_at:%Y-%m-%d %H:%M:%S}",
        Conversion.duration_ms: _ms,
        Conversion.error: lambda m, a: (m.error or "")[:80],
    }
    column_formatters_detail = {
        Conversion.duration_ms: _ms,
        Conversion.convert_ms: _ms,
        Conversion.describe_ms: _ms,
        Conversion.warnings: lambda m, a: "\n".join(m.warnings or []),
    }
