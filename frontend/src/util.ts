import type { Situacao, StatusDose } from "./api";

export const FUSO = "America/Sao_Paulo";

export const DIAS_CURTOS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
export const DIAS_LONGOS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];

export function hora(iso: string): string {
  return new Date(iso).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", timeZone: FUSO });
}

export function dataHora(iso: string): string {
  return new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: FUSO,
  });
}

/** "2026-11-23" -> "23/11/2026", sem passar por Date (evita erro de fuso em datas puras). */
export function dataBr(iso: string | null): string {
  if (!iso) return "";
  const [a, m, d] = iso.split("-");
  return `${d}/${m}/${a}`;
}

export function hojeIso(): string {
  return new Date().toLocaleDateString("sv-SE", { timeZone: FUSO });
}

export function dataExtenso(iso: string): string {
  const [a, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(a, m - 1, d, 12)).toLocaleDateString("pt-BR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  });
}

export function somarDias(iso: string, dias: number): string {
  const [a, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(a, m - 1, d + dias)).toISOString().slice(0, 10);
}

export function descreverDias(dias: number[]): string {
  if (dias.length === 7) return "Todos os dias";
  if (dias.length === 5 && dias.every((d) => d < 5)) return "Segunda a sexta";
  return dias.map((d) => DIAS_CURTOS[d]).join(", ");
}

// Status sempre com ícone + texto: nunca só cor.
export const ROTULO_STATUS: Record<StatusDose, { icone: string; texto: string }> = {
  pendente: { icone: "⏳", texto: "A tomar" },
  tomado: { icone: "✅", texto: "Tomado" },
  pulado: { icone: "⏭️", texto: "Pulado" },
  atrasado: { icone: "⚠️", texto: "Atrasado" },
};

export const ROTULO_SITUACAO: Record<Situacao, string> = {
  ativo: "Em tratamento",
  a_iniciar: "Ainda vai começar",
  encerrado: "Encerrado",
  suspenso: "Suspenso",
};

export function quantidade(q: string, unidade: string): string {
  return `${Number(q).toLocaleString("pt-BR")} ${unidade}`;
}
