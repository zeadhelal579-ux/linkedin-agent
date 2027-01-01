# الأرشيف ومحرر المسودة • LinkedIn Agent

تقرأ الواجهة /api/state. يصنّف core.py الوارد محليًا وتحضّر writing.py صياغة النص. تحفظ المسودات في أرشيف منفصل عن المنشورات.

للاختبار المعزول استخدم `python -m unittest discover -s tests`. التطبيق الأصلي يبدأ عبر `bash start.sh` على Linux ويقرأ مجلد container ويستخدم Ollama على 18434 والواجهة على 8765. استخدم نسخة بيانات اختبار فقط.

عند غياب النموذج راجع /api/status وخدمة Ollama المحلية. لا تتطلب تجربة القالب أي مفاتيح.

[ملفات التنفيذ](../docs/architecture/agent.md) · [الاختبارات](../CHECK-REPORT.md)

<!-- end-check -->
