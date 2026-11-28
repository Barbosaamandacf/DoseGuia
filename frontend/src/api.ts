// Cliente da API. Tipos espelham backend/src/doseguia/api/esquemas.py.

export type Situacao = "ativo" | "a_iniciar" | "encerrado" | "suspenso";
export type StatusDose = "pendente" | "tomado" | "pulado" | "atrasado";

export interface Usuario {
  id: number;
  nome: string;
  email: string;
}

export interface Paciente {
  id: number;
  nome: string;
  data_nascimento: string | null;
  observacoes: string;
  ativo: boolean;
  telegram_vinculado: boolean;
  codigo_vinculo: string;
  link_telegram: string | null;
  medicamentos_ativos: number;
}

export interface PacienteEntrada {
  nome: string;
  data_nascimento: string | null;
  observacoes: string;
}

export interface MedicamentoEntrada {
  nome: string;
  dosagem: string;
  quantidade_por_dose: string;
  unidade: string;
  horarios: string[];
  dias_semana: number[];
  data_inicio: string;
  data_fim: string | null;
  uso_continuo: boolean;
  observacoes: string;
}

export interface Medicamento extends MedicamentoEntrada {
  id: number;
  paciente_id: number;
  ativo: boolean;
  situacao: Situacao;
}

export interface Dose {
  id: number;
  previsto_em: string;
  status: StatusDose;
  registrado_em: string | null;
  origem: string | null;
  paciente_id: number;
  paciente: string;
  medicamento_id: number;
  medicamento: string;
  dosagem: string;
  quantidade: string;
  observacoes: string;
}

export interface Adesao {
  previstas: number;
  tomadas: number;
  puladas: number;
  sem_registro: number;
  percentual: number | null;
}

export interface Painel {
  dias: number;
  geral: Adesao;
  pacientes: (Adesao & {
    paciente_id: number;
    paciente: string;
    medicamentos: (Adesao & { medicamento_id: number; medicamento: string })[];
  })[];
  por_dia: { dia: string; previstas: number; tomadas: number }[];
}

export interface ReceitaItem {
  nome: string;
  dosagem: string;
  quantidade_por_dose: string | null;
  unidade: string;
  horarios: string[];
  dias_semana: number[];
  duracao_dias: number | null;
  uso_continuo: boolean;
  observacoes: string;
}

export class ErroApi extends Error {
  constructor(
    public status: number,
    mensagem: string,
  ) {
    super(mensagem);
  }
}

function mensagemDeErro(corpo: unknown, status: number): string {
  const detalhe = (corpo as { detail?: unknown })?.detail;
  if (typeof detalhe === "string") return detalhe;
  if (Array.isArray(detalhe) && detalhe.length > 0) {
    // Erro de validação do FastAPI: mostra a primeira mensagem, sem o prefixo técnico.
    const msg = String(detalhe[0]?.msg ?? "Dados inválidos.");
    return msg.replace(/^Value error, /, "");
  }
  return status >= 500 ? "Erro no servidor. Tente de novo." : "Não foi possível concluir.";
}

async function chamar<T>(caminho: string, opcoes: RequestInit = {}): Promise<T> {
  const ehFormulario = opcoes.body instanceof FormData;
  const resposta = await fetch(`/api${caminho}`, {
    credentials: "same-origin",
    ...opcoes,
    headers: ehFormulario ? opcoes.headers : { "Content-Type": "application/json", ...opcoes.headers },
  });
  if (resposta.status === 204) return undefined as T;
  const corpo = await resposta.json().catch(() => null);
  if (!resposta.ok) throw new ErroApi(resposta.status, mensagemDeErro(corpo, resposta.status));
  return corpo as T;
}

const json = (dados: unknown) => JSON.stringify(dados);

export const api = {
  eu: () => chamar<Usuario>("/auth/eu"),
  login: (email: string, senha: string) =>
    chamar<Usuario>("/auth/login", { method: "POST", body: json({ email, senha }) }),
  logout: () => chamar<void>("/auth/logout", { method: "POST" }),

  pacientes: (incluirInativos = false) =>
    chamar<Paciente[]>(`/pacientes?incluir_inativos=${incluirInativos}`),
  paciente: (id: number) => chamar<Paciente>(`/pacientes/${id}`),
  criarPaciente: (dados: PacienteEntrada) =>
    chamar<Paciente>("/pacientes", { method: "POST", body: json(dados) }),
  editarPaciente: (id: number, dados: PacienteEntrada) =>
    chamar<Paciente>(`/pacientes/${id}`, { method: "PUT", body: json(dados) }),
  ativoPaciente: (id: number, ativo: boolean) =>
    chamar<Paciente>(`/pacientes/${id}/ativo?ativo=${ativo}`, { method: "POST" }),
  excluirPaciente: (id: number) => chamar<void>(`/pacientes/${id}`, { method: "DELETE" }),

  medicamentos: (pacienteId: number) => chamar<Medicamento[]>(`/pacientes/${pacienteId}/medicamentos`),
  medicamento: (id: number) => chamar<Medicamento>(`/medicamentos/${id}`),
  criarMedicamento: (pacienteId: number, dados: MedicamentoEntrada) =>
    chamar<Medicamento>(`/pacientes/${pacienteId}/medicamentos`, { method: "POST", body: json(dados) }),
  editarMedicamento: (id: number, dados: MedicamentoEntrada) =>
    chamar<Medicamento>(`/medicamentos/${id}`, { method: "PUT", body: json(dados) }),
  ativoMedicamento: (id: number, ativo: boolean) =>
    chamar<Medicamento>(`/medicamentos/${id}/ativo?ativo=${ativo}`, { method: "POST" }),
  excluirMedicamento: (id: number) => chamar<void>(`/medicamentos/${id}`, { method: "DELETE" }),

  doses: (dia?: string) => chamar<Dose[]>(`/doses${dia ? `?dia=${dia}` : ""}`),
  registrar: (doseId: number, status: "tomado" | "pulado") =>
    chamar<Dose>(`/doses/${doseId}/registro`, { method: "POST", body: json({ status }) }),
  historico: (pacienteId: number, dias = 30) =>
    chamar<Dose[]>(`/pacientes/${pacienteId}/historico?dias=${dias}`),
  painel: (dias: number) => chamar<Painel>(`/painel?dias=${dias}`),

  lerReceita: (arquivo: File) => {
    const dados = new FormData();
    dados.append("arquivo", arquivo);
    return chamar<{ itens: ReceitaItem[]; aviso: string }>("/receita/leitura", {
      method: "POST",
      body: dados,
    });
  },
};
