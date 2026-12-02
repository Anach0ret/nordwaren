"""FAQ: условия заказа, оплаты, доставки, самовывоза и возврата — только из документа Nordwaren."""

from nordwaren.skills.nordwaren.application.faq.entries import FaqEntry, FaqHit, FaqIndex, FaqUnavailable, load_entries
from nordwaren.skills.nordwaren.application.faq.reference import NO_BASIS, FaqDesk

__all__ = ["NO_BASIS", "FaqDesk", "FaqEntry", "FaqHit", "FaqIndex", "FaqUnavailable", "load_entries"]
