import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { api, type PacienteEntrada } from "../api";

export function PacienteForm() {
  const { id } = useParams();
  const editando = id !== undefined;
  const navegar = useNavigate();
  const cliente = useQueryClient();
  const [dados, setDados] = useState<PacienteEntrada>({ nome: "", data_nascimento: null, observacoes: "" });

  const atual = useQuery({
    queryKey: ["paciente", Number(id)],
    queryFn: () => api.paciente(Number(id)),
    enabled: editando,
  });
  useEffect(() => {
    if (atual.data) {
      const { nome, data_nascimento, observacoes } = atual.data;
      setDados({ nome, data_nascimento, observacoes });
    }
  }, [atual.data]);

  const salvar = useMutation({
    mutationFn: () => (editando ? api.editarPaciente(Number(id), dados) : api.criarPaciente(dados)),
    onSuccess: (p) => {
      cliente.invalidateQueries({ queryKey: ["pacientes"] });
      cliente.setQueryData(["paciente", p.id], p);
      navegar(`/pacientes/${p.id}`);
    },
  });

  function enviar(e: FormEvent) {
    e.preventDefault();
    salvar.mutate();
  }

  return (
    <>
      <h1>{editando ? "Editar paciente" : "Novo paciente"}</h1>
      <form className="cartao" onSubmit={enviar} style={{ maxWidth: 640 }}>
        {salvar.error && (
          <div className="mensagem erro" role="alert">
            {salvar.error.message}
          </div>
        )}
        <div className="campo">
          <label htmlFor="nome">Nome</label>
          <input
            id="nome"
            required
            minLength={2}
            maxLength={120}
            value={dados.nome}
            onChange={(e) => setDados({ ...dados, nome: e.target.value })}
          />
        </div>
        <div className="campo">
          <label htmlFor="nascimento">
            Data de nascimento <span className="ajuda">(opcional)</span>
          </label>
          <input
            id="nascimento"
            type="date"
            value={dados.data_nascimento ?? ""}
            onChange={(e) => setDados({ ...dados, data_nascimento: e.target.value || null })}
          />
        </div>
        <div className="campo">
          <label htmlFor="obs">
            Observações <span className="ajuda">(alergias, preferências, contatos)</span>
          </label>
          <textarea
            id="obs"
            maxLength={2000}
            value={dados.observacoes}
            onChange={(e) => setDados({ ...dados, observacoes: e.target.value })}
          />
        </div>
        <div className="linha">
          <button type="submit" disabled={salvar.isPending}>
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
