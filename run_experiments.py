"""
Script para executar experimentos comparativos entre os três planejadores
"""
import subprocess
import time
import json
import sys
import io
sys.setrecursionlimit(5000)  # ou mais, dependendo do tamanho do problema

def run_planner(planner_script, problem_file):
    """Executa um planejador e captura os resultados em tempo real"""
    command = [sys.executable, planner_script, problem_file]

    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1,
            universal_newlines=True,
            encoding='utf-8',
            errors='replace'
        )

        output_lines = []
        # Lê a saída linha a linha enquanto o processo roda
        while True:
            line = process.stdout.readline()
            if not line and process.poll() is not None:
                break
            if line:
                print(line, end='')  # Mostra no terminal em tempo real
                output_lines.append(line)

        process.wait()
        output = ''.join(output_lines)
        success = process.returncode == 0
        return output, success

    except subprocess.TimeoutExpired:
        return f"TIMEOUT após 300s", False
    except FileNotFoundError:
        return f"ERROR: Script '{planner_script}' não encontrado.", False
    except Exception as e:
        return f"ERROR: {str(e)}", False

def parse_strips_output(output):
    """Parse da saída do STRIPS"""
    # ================================================================
    # CORREÇÃO UNICODE: Verifique o texto ASCII
    # ================================================================
    metrics = {'success': 'SOLUCAO ENCONTRADA' in output.upper()} # Mais robusto
    plan = []
    capture = False

    try:
        lines = output.splitlines() # Usar splitlines para robustez
        for line in lines:
            line_strip = line.strip()
            if 'Tempo:' in line:
                metrics['time'] = float(line.split(':')[1].strip().replace('s', ''))
            elif 'Nós expandidos:' in line:
                metrics['nodes'] = int(line.split(':')[1].strip())
            elif 'Tamanho do plano:' in line:
                metrics['plan_size'] = int(line.split(':')[1].strip().split()[0])
            
            # Extrair plano
            if 'Plano:' in line:
                capture = True
                continue
            if capture and line_strip and line_strip[0].isdigit():
                # Lida com "  1. action(p1)"
                action_part = line.split('.', 1)
                if len(action_part) > 1:
                    action = action_part[1].strip()
                    plan.append(action)
    except Exception as e:
        # Se houver erro no parse, marca como falha e guarda o erro
        metrics['success'] = False
        metrics['parse_error'] = f"Erro ao parsear STRIPS: {e}\nSaída:\n{output[:500]}" # Limita a saída

    metrics['plan'] = plan if metrics['success'] else []
    
    # Se encontrou o texto de sucesso mas o plano está vazio (plano de 0 ações)
    if metrics['success'] and not plan and metrics.get('plan_size', -1) == 0:
        pass # Mantém success=True e plano vazio
    # Se encontrou o texto mas o parse do plano falhou
    elif metrics['success'] and not plan and metrics.get('plan_size', -1) > 0:
         metrics['parse_error'] = "Encontrou 'SOLUCAO', mas falhou ao parsear o plano."
         metrics['success'] = False # Parse falhou

    return metrics


def parse_graphplan_output(output):
    """Parse da saída do Graphplan (CORRIGIDO)"""
    metrics = {'success': 'SOLUCAO ENCONTRADA' in output.upper()}
    plan = []
    capture = False

    try:
        lines = output.splitlines()
        for line in lines:
            line_strip = line.strip()
            if 'Tempo:' in line:
                metrics['time'] = float(line.split(':')[1].strip().replace('s', ''))
            elif 'Horizonte:' in line: # Horizonte encontrado
                metrics['horizon'] = int(line.split(':')[1].strip())
            elif 'Nós de extração:' in line: # Procura pela nova string
                metrics['extraction_nodes'] = int(line.split(':')[1].strip()) # Salva com chave diferente
            elif 'Tamanho do plano:' in line:
                metrics['plan_size'] = int(line.split(':')[1].strip().split()[0])
            
            # Extrair plano
            if 'Plano:' in line:
                capture = True
                continue
            if capture and line_strip and line_strip[0].isdigit():
                action_part = line.split('.', 1)
                if len(action_part) > 1:
                    action = action_part[1].strip()
                    plan.append(action)
    except Exception as e:
        metrics['success'] = False
        metrics['parse_error'] = f"Erro ao parsear Graphplan: {e}\nSaída:\n{output[:500]}"

    metrics['plan'] = plan if metrics['success'] else []
    return metrics


def parse_sat_output(output):
    """Parse da saída do SATPlan"""
    metrics = {'success': 'SOLUCAO ENCONTRADA' in output.upper()}
    plan = []
    capture = False

    try:
        lines = output.splitlines()
        for line in lines:
            line_strip = line.strip()
            if 'Tempo:' in line:
                metrics['time'] = float(line.split(':')[1].strip().replace('s', ''))
            elif 'Horizonte:' in line and 'Busca incremental' not in line and 'testado' not in line: # Horizonte da solução
                metrics['horizon'] = int(line.split(':')[1].strip())
            elif 'Variáveis:' in line:
                metrics['variables'] = int(line.split(':')[1].strip())
            elif 'Cláusulas:' in line:
                metrics['clauses'] = int(line.split(':')[1].strip())
            elif 'Tamanho do plano:' in line:
                metrics['plan_size'] = int(line.split(':')[1].strip().split()[0])
            
            # Extrair plano
            if 'Plano:' in line:
                capture = True
                continue
            if capture and line_strip and line_strip[0].isdigit():
                action_part = line.split('.', 1)
                if len(action_part) > 1:
                    action = action_part[1].strip()
                    plan.append(action)
    except Exception as e:
        metrics['success'] = False
        metrics['parse_error'] = f"Erro ao parsear SATPlan: {e}\nSaída:\n{output[:500]}"

    metrics['plan'] = plan if metrics['success'] else []
    return metrics


def run_experiments():
    """Executa todos os experimentos"""
    problems = ['problem1.pddl', 'problem2.pddl', 'problem3.pddl']
    planners = {
        'STRIPS': ('planner_strips.py', parse_strips_output),
        'Graphplan': ('planner_graphplan.py', parse_graphplan_output),
        'SATPlan': ('planner_sat.py', parse_sat_output)
    }
    
    results = {}
    
    print("="*80)
    print("EXPERIMENTOS COMPARATIVOS - PLANEJADORES CLASSICOS")
    print("="*80)
    
    for problem in problems:
        print(f"\n{'='*80}")
        print(f"PROBLEMA: {problem}")
        print(f"{'='*80}\n")
        
        results[problem] = {}
        
        for planner_name, (planner_script, parser) in planners.items():
            print(f"\n{'-'*60}")
            print(f"Executando {planner_name}...")
            print(f"{'-'*60}")
            
            output, success_run = run_planner(planner_script, problem)
            
            if success_run:
                metrics = parser(output)
                if not metrics.get('success', False) and 'parse_error' not in metrics:
                    metrics['output'] = output[:1000] 

                results[problem][planner_name] = metrics
                
                if metrics.get('success'):
                    print(f"(v) {planner_name} encontrou solucao")
                    print(f"  Tempo: {metrics.get('time', 'N/A'):.4f}s")
                    print(f"  Tamanho do plano: {metrics.get('plan_size', 'N/A')}")
                    if 'nodes' in metrics: # STRIPS
                        print(f"  Nos expandidos: {metrics['nodes']}")
                    if 'extraction_nodes' in metrics: # Graphplan
                        print(f"  Nos de extracao: {metrics['extraction_nodes']}")
                    if 'horizon' in metrics: # Graphplan, SATPlan
                        print(f"  Horizonte: {metrics['horizon']}")
                    if 'variables' in metrics: # SATPlan
                        print(f"  Variaveis SAT: {metrics['variables']}")
                    if 'clauses' in metrics: # SATPlan
                        print(f"  Clausulas SAT: {metrics['clauses']}")

                elif 'parse_error' in metrics:
                     print(f"(x) {planner_name}: Erro ao parsear a saida.")
                     print(f"  {metrics['parse_error']}")
                else:
                    print(f"(x) {planner_name}: Solucao nao encontrada ou falha interna.")

            else:
                print(f"(x) {planner_name}: Falha na execucao.")
                print(f"  {output}") # Mostra a mensagem de TIMEOUT ou ERROR
                results[problem][planner_name] = {'success': False, 'error': output}
    
    # Sumário comparativo
    print("\n" + "="*80)
    print("SUMARIO COMPARATIVO")
    print("="*80)
    
    for problem in problems:
        print(f"\n{problem}:")
        # Ajuste no cabeçalho
        print(f"{'Planejador':<15} {'Tempo (s)':<12} {'Plano':<8} {'Metrica Extra':<20} {'Vars/Clausulas'}")
        print("-"*75) # Ajustado tamanho
        
        for planner_name in planners.keys():
            metrics = results[problem].get(planner_name, {})
            if metrics.get('success'):
                time_str = f"{metrics.get('time', 0):.4f}"
                plan_str = str(metrics.get('plan_size', 'N/A'))
                extra_str = '-'
                vars_str = '-'
                
                # Ajuste na lógica para exibir a métrica extra correta
                if planner_name == 'STRIPS':
                    extra_str = f"Nos: {metrics.get('nodes', 'N/A')}"
                elif planner_name == 'Graphplan':
                    # Usa 'extraction_nodes' se existir, senão 'horizon'
                    nodes = metrics.get('extraction_nodes', 'N/A')
                    horiz = metrics.get('horizon', 'N/A')
                    extra_str = f"Nos Extras: {nodes} (H:{horiz})"
                else:  # SATPlan
                    extra_str = f"Horizonte: {metrics.get('horizon', 'N/A')}"
                    vars_str = f"{metrics.get('variables', 'N/A')}/{metrics.get('clauses', 'N/A')}"
                
                print(f"{planner_name:<15} {time_str:<12} {plan_str:<8} {extra_str:<20} {vars_str}")
            else:
                # Mostra o erro se disponível
                error_msg = metrics.get('error', 'FALHOU')
                if error_msg.startswith("TIMEOUT"):
                    error_msg = "TIMEOUT"
                elif "Erro ao parsear" in metrics.get('parse_error', ''):
                     error_msg = "ERRO PARSE"
                elif not metrics.get('success', True): # Se success é False mas não há erro específico
                    error_msg = "NAO ENCONTRADO"

                print(f"{planner_name:<15} {error_msg:<12}")
    
    # Salvar resultados em JSON
    try:
        with open('results.json', 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=True) 
        print("\n(v) Resultados salvos em results.json")
    except Exception as e:
        print(f"\n(x) Erro ao salvar results.json: {e}")
        
    print("="*80)


if __name__ == "__main__":
    run_experiments()

