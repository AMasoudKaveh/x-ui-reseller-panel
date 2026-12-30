import { useLanguage } from "../i18n/LanguageProvider";
import { formatBytes } from "../utils/formatBytes";

type Props = { used: number; limit: number; lifetime?: number };

export default function ClientUsage({ used, limit, lifetime }: Props) {
  const fa = useLanguage().language === "fa";
  const percent = limit > 0 ? Math.max(0, Math.min(100, used / limit * 100)) : 0;
  return (
    <div className="up-usage-cell">
      <div className="client-usage-caption">
        <span>{fa ? "دورهٔ جاری" : "Current cycle"}</span>
        <bdi dir="ltr">{formatBytes(used)} / {limit > 0 ? formatBytes(limit) : "∞"}</bdi>
      </div>
      <div className="up-usage-progress">
        <div className="up-usage-fill" style={{ width: `${percent}%` }} />
      </div>
      {lifetime != null && lifetime !== used && (
        <div className="client-usage-caption lifetime">
          <span>{fa ? "مجموع همهٔ دوره‌ها" : "All cycles"}</span>
          <bdi dir="ltr">{formatBytes(lifetime)}</bdi>
        </div>
      )}
    </div>
  );
}
