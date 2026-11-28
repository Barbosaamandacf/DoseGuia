import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, type Adesao, type Painel as DadosPainel } from "../api";
import { DIAS_CURTOS } from "../util";

const PERIODOS = [7, 30];

function pct(a: Adesao): string {
  return a.percentual === null ? "sem dados" : `${a.percentual.toLocaleString("pt-BR")}%`;
}

/** Painel de adesão: número de destaque, KPIs, barras por dia (série única) e tabela detalhada. */
export function Painel() {
  const [dias, setDias] = useState(7);
  const painel = useQuery({ queryKey: ["painel", dias], queryFn: () => api.painel(dias) });

  return (
    <>
      <div className="linha">
        <div>
          <h1>Acompanhamento</h1>
          <p className="sutil">Quanto do tratamento foi cumprido, pelo que foi registrado.</p>
        </div>
        <span className="espaco" />
        <div className="linha" role="group" aria-label="Período" style={{ gap: "0.4rem" }}>
          {PERIODOS.map((p) => (
            <button key={p} className={p === dias ? "" : "secundario"} aria-pressed={p === dias} onClick={() => setDias(p)}>
              {p} dias
            </button>
          ))}
        </div>
      </div>

      {painel.isPending && <p aria-busy="true">Carregando…</p>}
      {painel.error && <div className="mensagem erro">{painel.error.message}</div>}
      {painel.data && <Conteudo dados={painel.data} />}
    </>
  );
}

function Conteudo({ dados }: { dados: DadosPainel }) {
  const g = dados.geral;
  return (
    <>
      <div className="kpis" style={{ marginTop: "1rem" }}>
        <div className="cartao kpi heroi">
          <div className="sutil">Adesão no período</div>
          <div className="valor">{pct(g)}</div>
          <div className="sutil">
            {g.tomadas} de {g.previstas} doses tomadas
          </div>
        </div>
        <div className="cartao kpi">
          <div className="sutil">✅ Tomadas</div>
          <div className="valor">{g.tomadas}</div>
        </div>
        <div className="cartao kpi">
          <div className="sutil">⏭️ Puladas</div>
          <div className="valor">{g.puladas}</div>
        </div>
        <div className="cartao kpi">
          <div className="sutil">⚠️ Sem registro</div>
          <div className="valor">{g.sem_registro}</div>
        </div>
      </div>

      <section className="cartao" style={{ marginTop: "1rem" }}>
        <h3>Adesão por dia</h3>
        <p className="sutil" style={{ marginBottom: "0.75rem" }}>
          Percentual de doses tomadas em cada dia. Passe o mouse ou use Tab para ver os números.
        </p>
        <GraficoDias dados={dados.por_dia} />
      </section>

      <h2>Por paciente e medicamento</h2>
      {dados.pacientes.length === 0 && <p className="sutil">Ainda não há doses no período.</p>}
      {dados.pacientes.length > 0 && (
        <div className="tabela-rolagem">
          <table>
            <thead>
              <tr>
                <th>Paciente / medicamento</th>
                <th className="num">Previstas</th>
                <th className="num">Tomadas</th>
                <th className="num">Puladas</th>
                <th className="num">Sem registro</th>
                <th className="num">Adesão</th>
              </tr>
            </thead>
            <tbody>
              {dados.pacientes.flatMap((p) => [
                <tr key={`p${p.paciente_id}`} style={{ background: "var(--neutro-fundo)" }}>
                  <th scope="row" style={{ color: "var(--texto)" }}>
                    {p.paciente}
                  </th>
                  <LinhaNumeros a={p} />
                </tr>,
                ...p.medicamentos.map((m) => (
                  <tr key={`m${m.medicamento_id}`}>
                    <td style={{ paddingLeft: "1.75rem" }}>{m.medicamento}</td>
                    <LinhaNumeros a={m} />
                  </tr>
                )),
              ])}
            </tbody>
          </table>
        </div>
      )}
      <p className="sutil" style={{ marginTop: "0.75rem" }}>
        Doses ainda dentro dos 30 minutos de tolerância não entram na conta. "Sem registro" significa que ninguém marcou
        a dose, não necessariamente que ela não foi tomada.
      </p>
    </>
  );
}

function LinhaNumeros({ a }: { a: Adesao }) {
  return (
    <>
      <td className="num">{a.previstas}</td>
      <td className="num">{a.tomadas}</td>
      <td className="num">{a.puladas}</td>
      <td className="num">{a.sem_registro}</td>
      <td className="num">
        <div className="linha" style={{ justifyContent: "flex-end", gap: "0.5rem", flexWrap: "nowrap" }}>
          <div className="medidor" aria-hidden="true">
            <span style={{ width: `${a.percentual ?? 0}%` }} />
          </div>
          <strong>{pct(a)}</strong>
        </div>
      </td>
    </>
  );
}

function GraficoDias({ dados }: { dados: DadosPainel["por_dia"] }) {
  const [foco, setFoco] = useState<number | null>(null);
  const n = dados.length;
  const mostrarRotulo = (i: number) => n <= 10 || i % 5 === 0 || i === n - 1;

  const rotulo = (dia: string) => {
    const [a, m, d] = dia.split("-").map(Number);
    const semana = (new Date(Date.UTC(a, m - 1, d)).getUTCDay() + 6) % 7;
    return n <= 10 ? `${DIAS_CURTOS[semana]} ${d}` : `${d}/${m}`;
  };

  return (
    <div className="grafico">
      <div className="barras" onMouseLeave={() => setFoco(null)}>
        {dados.map((d, i) => {
          const p = d.previstas ? (100 * d.tomadas) / d.previstas : null;
          const texto =
            p === null
              ? `${rotulo(d.dia)}: sem doses para avaliar`
              : `${rotulo(d.dia)}: ${Math.round(p)}% (${d.tomadas} de ${d.previstas})`;
          return (
            <button
              key={d.dia}
              type="button"
              className="barra-alvo"
              aria-label={texto}
              onMouseEnter={() => setFoco(i)}
              onFocus={() => setFoco(i)}
              onBlur={() => setFoco(null)}
            >
              <span className={p === null || p === 0 ? "barra vazia" : "barra"} style={p ? { height: `${p}%` } : undefined} />
            </button>
          );
        })}
      </div>
      <div className="eixo-x" aria-hidden="true">
        {dados.map((d, i) => (
          <span key={d.dia}>{mostrarRotulo(i) ? rotulo(d.dia) : ""}</span>
        ))}
      </div>
      {foco !== null && (
        <div className="dica" role="status" style={{ left: `${((foco + 0.5) / n) * 100}%`, top: 0 }}>
          {(() => {
            const d = dados[foco];
            if (!d.previstas) return `${rotulo(d.dia)}: sem doses para avaliar`;
            return `${rotulo(d.dia)}: ${Math.round((100 * d.tomadas) / d.previstas)}% · ${d.tomadas} de ${d.previstas}`;
          })()}
        </div>
      )}
    </div>
  );
}
