import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";

import { api, ErroApi } from "./api";
import { Hoje } from "./paginas/Hoje";
import { Login } from "./paginas/Login";
import { MedicamentoForm } from "./paginas/MedicamentoForm";
import { PacienteDetalhe } from "./paginas/PacienteDetalhe";
import { PacienteForm } from "./paginas/PacienteForm";
import { Pacientes } from "./paginas/Pacientes";
import { Painel } from "./paginas/Painel";

export function App() {
  const cliente = useQueryClient();
  const eu = useQuery({ queryKey: ["eu"], queryFn: api.eu });
  const sair = useMutation({
    mutationFn: api.logout,
    onSuccess: () => cliente.clear(),
  });

  if (eu.isPending) return <main aria-busy="true">Carregando…</main>;
  if (eu.error) {
    if (eu.error instanceof ErroApi && eu.error.status === 401) return <Login />;
    return <main className="mensagem erro">Não foi possível conectar ao servidor.</main>;
  }

  return (
    <>
      <a href="#conteudo" className="pular-conteudo">
        Ir para o conteúdo
      </a>
      <header className="topo">
        <div className="topo-interno">
          <NavLink to="/" className="marca">
            💊 DoseGuia
          </NavLink>
          <nav className="menu" aria-label="Principal">
            <NavLink to="/" end>
              Hoje
            </NavLink>
            <NavLink to="/pacientes">Pacientes</NavLink>
            <NavLink to="/painel">Acompanhamento</NavLink>
          </nav>
          <span className="sutil">{eu.data.nome}</span>
          <button className="secundario" onClick={() => sair.mutate()}>
            Sair
          </button>
        </div>
      </header>
      <main id="conteudo">
        <Routes>
          <Route path="/" element={<Hoje />} />
          <Route path="/pacientes" element={<Pacientes />} />
          <Route path="/pacientes/novo" element={<PacienteForm />} />
          <Route path="/pacientes/:id" element={<PacienteDetalhe />} />
          <Route path="/pacientes/:id/editar" element={<PacienteForm />} />
          <Route path="/pacientes/:id/medicamentos/novo" element={<MedicamentoForm />} />
          <Route path="/medicamentos/:medId/editar" element={<MedicamentoForm />} />
          <Route path="/painel" element={<Painel />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <footer className="rodape-aviso">
        O DoseGuia organiza e lembra os horários cadastrados. Ele não substitui a orientação de
        médicos e farmacêuticos e não sugere mudanças de medicamento ou dose.
      </footer>
    </>
  );
}
