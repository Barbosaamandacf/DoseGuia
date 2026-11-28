import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { api, type MedicamentoEntrada, type ReceitaItem } from "../api";
import { DIAS_LONGOS, hojeIso, somarDias } from "../util";

const VAZIO: MedicamentoEntrada = {
  nome: "",
  dosagem: "",
  quantidade_por_dose: "1",
  unidade: "comprimido",
  horarios: ["08:00"],
  dias_semana: [0, 1, 2, 3, 4, 5, 6],
  data_inicio: hojeIso(),
  data_fim: null,
  uso_continuo: false,
  observacoes: "",
};

const UNIDADES = ["comprimido", "cápsula", "ml", "gota", "sachê", "aplicação", "UI", "jato"];

export function MedicamentoForm() {
  const params = useParams();
  const medId = params.medId ? Number(params.medId) : undefined;
  const editando = medId !== undefined;
  const navegar = useNavigate();
  const cliente = useQueryClient();
  const [dados, setDados] = useState<MedicamentoEntrada>(VAZIO);
  const [pacienteId, setPacienteId] = useState<number | undefined>(params.id ? Number(params.id) : undefined);

  const atual = useQuery({
    queryKey: ["medicamento", medId],
    queryFn: () => api.medicamento(medId!),
    enabled: editando,
  });
  useEffect(() => {
    if (!atual.data) return;
    const m = atual.data;
    setPacienteId(m.paciente_id);
    setDados({
      nome: m.nome,
      dosagem: m.dosagem,
      quantidade_por_dose: String(Number(m.quantidade_por_dose)),
      unidade: m.unidade,
      horarios: m.horarios.map((h) => h.slice(0, 5)),
      dias_semana: m.dias_semana,
      data_inicio: m.data_inicio,
      data_fim: m.data_fim,
      uso_continuo: m.uso_continuo,
      observacoes: m.observacoes,
    });
  }, [atual.data]);

  const salvar = useMutation({
    mutationFn: () => {
      const corpo = { ...dados, data_fim: dados.uso_continuo ? null : dados.data_fim };
      return editando ? api.editarMedicamento(medId!, corpo) : api.criarMedicamento(pacienteId!, corpo);
    },
    onSuccess: (m) => {
      cliente.invalidateQueries({ queryKey: ["medicamentos", m.paciente_id] });
      cliente.invalidateQueries({ queryKey: ["paciente", m.paciente_id] });
      cliente.invalidateQueries({ queryKey: ["doses"] });
      cliente.invalidateQueries({ queryKey: ["painel"] });
      navegar(`/pacientes/${m.paciente_id}`);
    },
  });

  const alterar = <K extends keyof MedicamentoEntrada>(campo: K, valor: MedicamentoEntrada[K]) =>
    setDados((d) => ({ ...d, [campo]: valor }));

  function alternarDia(dia: number) {
    alterar(
      "dias_semana",
      dados.dias_semana.includes(dia)
        ? dados.dias_semana.filter((d) => d !== dia)
        : [...dados.dias_semana, dia].sort(),
    );
  }

  function aplicarReceita(item: ReceitaItem) {
    setDados((d) => ({
      ...d,
      nome: item.nome || d.nome,
      dosagem: item.dosagem || d.dosagem,
      quantidade_por_dose: item.quantidade_por_dose ? String(item.quantidade_por_dose) : d.quantidade_por_dose,
      unidade: item.unidade || d.unidade,
      horarios: item.horarios.length ? item.horarios.map((h) => h.slice(0, 5)) : d.horarios,
      dias_semana: item.dias_semana.length ? item.dias_semana : d.dias_semana,
      uso_continuo: item.uso_continuo,
      data_fim:
        !item.uso_continuo && item.duracao_dias ? somarDias(d.data_inicio, item.duracao_dias - 1) : d.data_fim,
      observacoes: item.observacoes || d.observacoes,
    }));
  }

  function enviar(e: FormEvent) {
    e.preventDefault();
    salvar.mutate();
  }

  return (
    <>
      <h1>{editando ? "Editar medicamento" : "Novo medicamento"}</h1>
      {!editando && <LeituraReceita aoEscolher={aplicarReceita} />}

      <form className="cartao" onSubmit={enviar}>
        {salvar.error && (
          <div className="mensagem erro" role="alert">
            {salvar.error.message}
          </div>
        )}
        <div className="form-grade">
          <div className="campo">
            <label htmlFor="nome">Nome do medicamento</label>
            <input id="nome" required value={dados.nome} onChange={(e) => alterar("nome", e.target.value)} />
          </div>
          <div className="campo">
            <label htmlFor="dosagem">
              Dosagem <span className="ajuda">(como na receita, ex.: 500 mg)</span>
            </label>
            <input id="dosagem" required value={dados.dosagem} onChange={(e) => alterar("dosagem", e.target.value)} />
          </div>
          <div className="campo">
            <label htmlFor="qtd">Quantidade por vez</label>
            <input
              id="qtd"
              type="number"
              min="0.01"
              step="0.01"
              required
              value={dados.quantidade_por_dose}
              onChange={(e) => alterar("quantidade_por_dose", e.target.value)}
            />
          </div>
          <div className="campo">
            <label htmlFor="unidade">Unidade</label>
            <input
              id="unidade"
              list="unidades"
              required
              value={dados.unidade}
              onChange={(e) => alterar("unidade", e.target.value)}
            />
            <datalist id="unidades">
              {UNIDADES.map((u) => (
                <option key={u} value={u} />
              ))}
            </datalist>
          </div>
        </div>

        <fieldset className="campo" style={{ border: "none", padding: 0, margin: "0 0 1rem" }}>
          <legend style={{ fontWeight: 600, marginBottom: "0.25rem" }}>Horários</legend>
          <div className="linha" style={{ gap: "0.5rem" }}>
            {dados.horarios.map((h, i) => (
              <div key={i} className="linha" style={{ gap: "0.25rem" }}>
                <input
                  type="time"
                  required
                  aria-label={`Horário ${i + 1}`}
                  value={h}
                  style={{ width: "9rem" }}
                  onChange={(e) =>
                    alterar(
                      "horarios",
                      dados.horarios.map((x, j) => (j === i ? e.target.value : x)),
                    )
                  }
                />
                {dados.horarios.length > 1 && (
                  <button
                    type="button"
                    className="secundario"
                    aria-label={`Remover horário ${h}`}
                    onClick={() => alterar("horarios", dados.horarios.filter((_, j) => j !== i))}
                  >
                    ✕
                  </button>
                )}
              </div>
            ))}
            <button type="button" className="secundario" onClick={() => alterar("horarios", [...dados.horarios, "12:00"])}>
              + Horário
            </button>
          </div>
        </fieldset>

        <fieldset className="campo" style={{ border: "none", padding: 0, margin: "0 0 1rem" }}>
          <legend style={{ fontWeight: 600, marginBottom: "0.25rem" }}>Dias da semana</legend>
          <div className="dias">
            {DIAS_LONGOS.map((nome, dia) => (
              <label key={dia}>
                <input type="checkbox" checked={dados.dias_semana.includes(dia)} onChange={() => alternarDia(dia)} />
                {nome}
              </label>
            ))}
          </div>
          {dados.dias_semana.length === 0 && <p className="mensagem erro">Escolha pelo menos um dia.</p>}
        </fieldset>

        <label className="caixa">
          <input
            type="checkbox"
            checked={dados.uso_continuo}
            onChange={(e) => alterar("uso_continuo", e.target.checked)}
          />
          Uso contínuo (sem data para terminar)
        </label>

        <div className="form-grade">
          <div className="campo">
            <label htmlFor="inicio">Início do tratamento</label>
            <input
              id="inicio"
              type="date"
              required
              value={dados.data_inicio}
              onChange={(e) => alterar("data_inicio", e.target.value)}
            />
          </div>
          {!dados.uso_continuo && (
            <div className="campo">
              <label htmlFor="fim">
                Último dia <span className="ajuda">(deixe vazio se não souber)</span>
              </label>
              <input
                id="fim"
                type="date"
                min={dados.data_inicio}
                value={dados.data_fim ?? ""}
                onChange={(e) => alterar("data_fim", e.target.value || null)}
              />
            </div>
          )}
        </div>

        <div className="campo">
          <label htmlFor="obs">
            Observações <span className="ajuda">(ex.: em jejum, após o almoço)</span>
          </label>
          <textarea id="obs" value={dados.observacoes} onChange={(e) => alterar("observacoes", e.target.value)} />
        </div>

        <div className="linha">
          <button type="submit" disabled={salvar.isPending || dados.dias_semana.length === 0}>
            Salvar
          </button>
          <button type="button" className="secundario" onClick={() => navegar(-1)}>
            Cancelar
          </button>
        </div>
      </form>
    </>
  );
}

/** IA aplicada: foto da receita pré-preenche o formulário. Nada é salvo sem revisão. */
function LeituraReceita({ aoEscolher }: { aoEscolher: (item: ReceitaItem) => void }) {
  const ler = useMutation({ mutationFn: api.lerReceita });

  return (
    <section className="cartao" aria-labelledby="titulo-receita">
      <h3 id="titulo-receita">📷 Preencher a partir da foto da receita (opcional)</h3>
      <p className="sutil">
        A IA transcreve o que está escrito e preenche o formulário abaixo. Confira cada campo com a receita antes
        de salvar.
      </p>
      <input
        type="file"
        accept="image/jpeg,image/png,image/webp"
        aria-label="Foto da receita"
        disabled={ler.isPending}
        onChange={(e) => {
          const arquivo = e.target.files?.[0];
          if (arquivo) ler.mutate(arquivo);
        }}
        style={{ marginTop: "0.5rem" }}
      />
      {ler.isPending && <p aria-live="polite">Lendo a receita…</p>}
      {ler.error && (
        <div className="mensagem erro" role="alert" style={{ marginTop: "0.5rem" }}>
          {ler.error.message}
        </div>
      )}
      {ler.data && (
        <div style={{ marginTop: "0.75rem" }}>
          <div className="mensagem info">{ler.data.aviso}</div>
          {ler.data.itens.length === 0 && <p>Nenhum medicamento legível na foto.</p>}
          <div className="linha" style={{ gap: "0.5rem" }}>
            {ler.data.itens.map((item, i) => (
              <button key={i} type="button" className="secundario" onClick={() => aoEscolher(item)}>
                Usar: {item.nome} {item.dosagem}
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
