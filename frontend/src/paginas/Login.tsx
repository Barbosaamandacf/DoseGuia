import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api } from "../api";

export function Login() {
  const cliente = useQueryClient();
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const entrar = useMutation({
    mutationFn: () => api.login(email, senha),
    onSuccess: (usuario) => cliente.setQueryData(["eu"], usuario),
  });

  function enviar(e: FormEvent) {
    e.preventDefault();
    entrar.mutate();
  }

  return (
    <main style={{ maxWidth: 440 }}>
      <h1>💊 DoseGuia</h1>
      <p className="sutil" style={{ marginBottom: "1.5rem" }}>
        Organize os medicamentos e receba lembretes nos horários certos.
      </p>
      <form className="cartao" onSubmit={enviar}>
        {entrar.error && (
          <div className="mensagem erro" role="alert">
            {entrar.error.message}
          </div>
        )}
        <div className="campo">
          <label htmlFor="email">E-mail</label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div className="campo">
          <label htmlFor="senha">Senha</label>
          <input
            id="senha"
            type="password"
            autoComplete="current-password"
            required
            value={senha}
            onChange={(e) => setSenha(e.target.value)}
          />
        </div>
        <button type="submit" disabled={entrar.isPending} style={{ width: "100%" }}>
          {entrar.isPending ? "Entrando…" : "Entrar"}
        </button>
      </form>
    </main>
  );
}
