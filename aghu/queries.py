# aghu/queries.py

class PacienteQuery:
    @staticmethod
    def lista_pacientes():
        return """
            SELECT
                pac.prontuario,
                CASE
                    WHEN char_length(pac.nome_social) >= 3 THEN pac.nome_social
                    ELSE pac.nome
                END AS nome,
                TO_CHAR(pac.dt_nascimento, 'DD/MM/YYYY') AS data_nascimento,
                pac.nome_mae
            FROM agh.aip_pacientes pac
            WHERE pac.prontuario IS NOT NULL
            ORDER BY pac.nome
            LIMIT 100
        """

    @staticmethod
    def lista_todos():
        return """
            SELECT
                pacientes.prontuario,
                CASE
                    WHEN char_length(pacientes.nome_social) >= 3 THEN pacientes.nome_social
                    ELSE pacientes.nome
                END AS nome,
                pacientes.dt_nascimento,
                pacientes.sexo,
                pacientes.nome_mae,
                pacientes.cpf,
                internacoes.dthr_internacao AS data_internacao,
                leitos.lto_id AS leito,
                unidades.descricao AS unidade_internacao
            FROM agh.ain_internacoes internacoes
            LEFT JOIN agh.aip_pacientes pacientes 
                ON internacoes.pac_codigo = pacientes.codigo
            LEFT JOIN agh.ain_leitos leitos ON internacoes.lto_lto_id = leitos.lto_id
            LEFT JOIN agh.agh_unidades_funcionais unidades ON internacoes.unf_seq = unidades.seq
            WHERE internacoes.dthr_alta_medica IS NULL
              AND internacoes.lto_lto_id IS NOT NULL
            ORDER BY internacoes.dthr_internacao DESC
            LIMIT 100
        """

    @staticmethod
    def buscar_por_nome_ou_prontuario():
        return """
            SELECT 
                pac.prontuario,
                CASE
                    WHEN char_length(pac.nome_social) >= 3 THEN pac.nome_social
                    ELSE pac.nome
                END AS nome,
                pac.nome_mae,
                TO_CHAR(pac.dt_nascimento, 'DD/MM/YYYY') AS data_nascimento
            FROM agh.aip_pacientes pac
            WHERE 
                (pac.prontuario = %s)
                OR (
                    (char_length(pac.nome_social) >= 3 AND pac.nome_social ILIKE %s)
                    OR
                    (char_length(pac.nome_social) < 3 AND pac.nome ILIKE %s)
                )
            ORDER BY pac.nome
            LIMIT 100
        """

    @staticmethod
    def detalhes_por_prontuario():
        return """
            SELECT 
                pac.prontuario,
                COALESCE(pac.nome, pac.nome_social) AS nome,
                pac.nome_social,
                pac.nome_mae,
                TO_CHAR(pac.dt_nascimento, 'DD/MM/YYYY') AS data_nascimento,
                CAST(EXTRACT(YEAR FROM AGE(CURRENT_DATE, pac.dt_nascimento)) AS INTEGER) AS idade,
                pac.uf_sigla AS uf,
                pac.cor,
                pac.sexo,
                pac.nome_pai,
                pac.naturalidade,
                '(' || pac.ddd_fone_residencial || ') ' || pac.fone_residencial AS telefone_residencial,
                pac.estado_civil,
                pac.cpf,
                TO_CHAR(pac.dt_obito, 'DD/MM/YYYY') AS data_obito,
                pac.rg,
                pac.nro_cartao_saude AS cnes,
                pac.sexo_biologico,
                intern.dthr_internacao AS data_internacao,
                leito.lto_id AS leito,
                unidade.descricao AS unidade_internacao
            FROM agh.aip_pacientes pac
            LEFT JOIN agh.ain_internacoes intern ON intern.pac_codigo = pac.codigo
            LEFT JOIN agh.ain_leitos leito ON intern.lto_lto_id = leito.lto_id
            LEFT JOIN agh.agh_unidades_funcionais unidade ON intern.unf_seq = unidade.seq
            WHERE pac.prontuario = %s
            ORDER BY intern.dthr_internacao DESC
            LIMIT 1
        """

    @staticmethod
    def lista_por_prontuarios():
        return """
            SELECT
                pac.prontuario,
                CASE
                    WHEN char_length(pac.nome_social) >= 3 THEN pac.nome_social
                    ELSE pac.nome
                END AS nome,
                TO_CHAR(pac.dt_nascimento, 'DD/MM/YYYY') AS dt_nascimento,
                pac.nome_mae
            FROM agh.aip_pacientes pac
            WHERE pac.prontuario = ANY(%s)
        """


class ConsultasAGHU:
    @staticmethod
    def verificar_internacao_por_prontuario():
        return """
            SELECT
                pacientes.prontuario,
                CASE 
                    WHEN char_length(pacientes.nome_social) >= 3 THEN pacientes.nome_social
                    ELSE pacientes.nome
                END AS nome,
                TO_CHAR(pacientes.dt_nascimento, 'DD/MM/YYYY') AS data_nascimento,
                pacientes.nome_mae,
                internacoes.dthr_internacao AS data_internacao,
                leitos.lto_id AS leito,
                unidades.descricao AS unidade_internacao
            FROM agh.ain_internacoes AS internacoes
            LEFT JOIN agh.aip_pacientes AS pacientes ON internacoes.pac_codigo = pacientes.codigo
            LEFT JOIN agh.ain_leitos AS leitos ON internacoes.lto_lto_id = leitos.lto_id
            LEFT JOIN agh.agh_unidades_funcionais AS unidades ON internacoes.unf_seq = unidades.seq
            WHERE internacoes.dthr_alta_medica IS NULL
              AND internacoes.lto_lto_id IS NOT NULL
              AND pacientes.prontuario = %s
            ORDER BY internacoes.dthr_internacao DESC
            LIMIT 1;
        """
