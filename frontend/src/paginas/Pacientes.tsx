import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api";

export function Pacientes() {
  const [inativos, setInativos] = useState(false);
  const pacientes = useQuery({
    queryKey: ["pacientes", inativos],
    queryFn: () => api.pacientes(inativos),
  });

  return (
    <>
      <div className="linha">
        <h1>Pacientes</h1>
        <span className="espaco" />
        <Link to="/pacientes/novo" className="botao">
          + Novo paciente
        </Link>
      </div>
      <label className="caixa">
        <input type="checkbox" checked={inativos} onChange={(e) => setInativos(e.target.checked)} />
        Mostrar cadastros desativados
      </label>

      {pacientes.isPending && <p aria-busy="true">Carregando…</p>}
      {pacientes.error && <div className="mensagem erro">{pacientes.error.message}</div>}
      {pacientes.data?.length === 0 && (
        <div className="cartao">Nenhum paciente cadastrado ainda.</div>
      )}
      <div className="grade">
        {pacientes.data?.map((p) => (
          <Link
            key={p.id}
            to={`/pacientes/${p.id}`}
            className="cartao"
            style={{ textDecoration: "none", color: "inherit" }}
          >
            <h3>{p.nome}</h3>
            <p className="sutil">
              {p.medicamentos_ativos} {p.medicamentos_ativos === 1 ? "medicamento" : "medicamentos"} em
              tratamento
            </p>
            <div className="linha" style={{ marginTop: "0.5rem", gap: "0.4rem" }}>
              {!p.ativo && <span className="etiqueta suspenso">Desativado</span>}
              <span className={`etiqueta ${p.telegram_vinculado ? "ativo" : "a_iniciar"}`}>
                {p.telegram_vinculado ? "🔔 Lembretes no Telegram" : "🔕 Telegram não vinculado"}
              </span>
            </div>
          </Link>
        ))}
      </div>
    </>
  );
}
