from sqladmin import ModelView
from sqladmin.filters import AllUniqueStringValuesFilter, BooleanFilter, OperationColumnFilter

from app.models import Conversion


def _ms(m, attr):
    v = getattr(m, attr)
    return None if v is None else f"{v / 1000:.1f} s"


class ConversionAdmin(ModelView, model=Conversion):
    name = "Request"
    name_plural = "Request journal"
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
        AllUniqueStringValuesFilter(Conversion.client, title="Client"),
        OperationColumnFilter(Conversion.status, title="Status"),
        AllUniqueStringValuesFilter(Conversion.model, title="Model"),
        BooleanFilter(Conversion.describe_images, title="Image descriptions"),
    ]
    column_labels = {
        Conversion.created_at: "Time",
        Conversion.request_id: "Request ID",
        Conversion.client: "Client",
        Conversion.file: "File",
        Conversion.size_kb: "Size, KB",
        Conversion.status: "Status",
        Conversion.error: "Error",
        Conversion.duration_ms: "Total",
        Conversion.convert_ms: "Conversion",
        Conversion.describe_ms: "Image descriptions",
        Conversion.describe_images: "Describe images",
        Conversion.provider: "Provider",
        Conversion.model: "Model",
        Conversion.prompt_version: "Prompt",
        Conversion.images: "Images",
        Conversion.described: "Described",
        Conversion.failed: "Failed",
        Conversion.input_tokens: "Input tokens",
        Conversion.output_tokens: "Output tokens",
        Conversion.md_chars: "Markdown chars",
        Conversion.warnings: "Warnings",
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
