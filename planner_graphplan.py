"""
Planejador Graphplan com detecção de mutex e extração regressiva
"""
import time
import re
from typing import List, Set, Tuple, Dict
from collections import defaultdict


class PDDLParser:
    """Parser simples para PDDL (VERSÃO ROBUSTA)"""
    
    @staticmethod
    def parse_problem(problem_text):
        """Parse robusto de problema PDDL"""
        objects = {}
        init = set()
        goal = set()

        # OBJETOS
        obj_match = re.search(r'\(:objects(.*?)\)', problem_text, re.DOTALL)
        if obj_match:
            obj_text = obj_match.group(1)
            lines = obj_text.strip().split('\n')
            for line in lines:
                line = line.strip()
                if '-' in line:
                    parts = line.split('-')
                    obj_names = parts[0].strip().split()
                    obj_type = parts[1].strip()
                    for obj in obj_names:
                        objects[obj] = obj_type

        # INIT
        init_match = re.search(r'\(:init(.*?)\)\s*\(:goal', problem_text, re.DOTALL)
        if init_match:
            init_text = init_match.group(1)
            predicates = re.findall(r'\([^\(\)]+\)', init_text)
            for pred in predicates:
                init.add(pred.strip())

        # GOAL
        goal_start = problem_text.find("(:goal")
        if goal_start != -1:
            first_paren = problem_text.find("(", goal_start + len("(:goal"))
            if first_paren != -1:
                count = 0
                goal_str = ""
                for ch in problem_text[first_paren:]:
                    if ch == '(':
                        count += 1
                    elif ch == ')':
                        count -= 1
                    goal_str += ch
                    if count == 0:
                        break

                if goal_str.strip().startswith("(and"):
                    inner = re.search(r'\(and(.*?)\)$', goal_str.strip(), re.DOTALL)
                    if inner:
                        goal_str = inner.group(1)

                predicates = re.findall(r'\([^\(\)]+\)', goal_str)
                for pred in predicates:
                    goal.add(pred.strip())

        return objects, init, goal


class Action:
    """Representa uma ação ground (versão Graphplan com hash)"""
    
    def __init__(self, name, params, preconditions, add_effects, del_effects):
        self.name = name
        self.params = params
        self.preconditions = frozenset(preconditions)
        self.add_effects = frozenset(add_effects)
        self.del_effects = frozenset(del_effects)
        # Assinatura é crucial para mutex e busca
        self.signature = f"{name}({','.join(params)})"
    
    def __str__(self):
        return self.signature
    
    def __repr__(self):
        return self.signature
    
    def __hash__(self):
        return hash(self.signature)
    
    def __eq__(self, other):
        if not isinstance(other, Action):
            return False
        return self.signature == other.signature


class GraphplanLevel:
    """Representa um nível do planning graph"""
    
    def __init__(self, level_num):
        self.level = level_num
        self.propositions = set()
        self.actions = set()
        self.prop_mutexes = set()
        self.action_mutexes = set()
        self.prop_producers = defaultdict(set)


class Graphplan:
    """Planejador Graphplan"""
    
    def __init__(self):
        self.action_schemas = []
        self.objects = {}
        self.levels = []
        self.nodes_expanded = 0 # Usado na extração
        self.debug = False
    
    def add_action_schema(self, name, param_names, param_types, preconditions, add_effects, del_effects):
        """Adiciona um esquema de ação (estilo padronizado)"""
        self.action_schemas.append({
            'name': name,
            'param_names': param_names,
            'param_types': param_types,
            'preconditions': preconditions,
            'add_effects': add_effects,
            'del_effects': del_effects
        })
    
    def ground_actions(self):
        """Gera todas as ações concretas (estilo padronizado)"""
        grounded = []
        
        for schema in self.action_schemas:
            param_combinations = self._generate_param_combinations(schema['param_types'])
            
            for params in param_combinations:
                param_map = {schema['param_names'][i]: params[i] for i in range(len(params))}
                
                preconds = set(self._substitute_params_by_name(p, param_map) for p in schema['preconditions'])
                add_effs = set(self._substitute_params_by_name(e, param_map) for e in schema['add_effects'])
                del_effs = set(self._substitute_params_by_name(e, param_map) for e in schema['del_effects'])
                
                action = Action(schema['name'], params, preconds, add_effs, del_effs)
                grounded.append(action)
        
        return grounded
    
    def _generate_param_combinations(self, param_types):
        """Gera todas as combinações válidas de objetos"""
        if not param_types:
            return [[]]
        
        combinations = []
        first_type = param_types[0]
        rest_types = param_types[1:]
        
        first_objects = [obj for obj, typ in self.objects.items() if typ == first_type]
        rest_combinations = self._generate_param_combinations(rest_types)
        
        for obj in first_objects:
            for rest in rest_combinations:
                combinations.append([obj] + rest)
        
        return combinations
    
    def _substitute_params_by_name(self, template, param_map):
        """Substitui parâmetros (estilo padronizado)"""
        result = template
        sorted_params = sorted(param_map.items(), key=lambda x: len(x[0]), reverse=True)
        for param_name, param_value in sorted_params:
            result = result.replace(param_name, param_value)
        return result
    
    def expand_graph(self, init_state, goal_state, max_levels=20):
        """Expande o planning graph"""
        self.levels = []
        all_ground_actions = self.ground_actions()
        
        # Nível 0: estado inicial
        level0 = GraphplanLevel(0)
        level0.propositions = set(init_state)
        self.levels.append(level0)
        
        if self.debug:
            print(f"[DEBUG] Total de ações ground: {len(all_ground_actions)}")
            print(f"[DEBUG] Nível 0: {len(level0.propositions)} proposições.")
        
        for i in range(max_levels):
            prev_level = self.levels[-1]
            prev_props = prev_level.propositions
            prev_mutexes = prev_level.prop_mutexes
            
            # Ações aplicáveis (precondições existem e não são mutex)
            applicable_actions = []
            for a in all_ground_actions:
                if a.preconditions.issubset(prev_props):
                    if not self._has_mutex_preconditions(a.preconditions, prev_mutexes):
                        applicable_actions.append(a)
            
            # Adicionar ações de persistência (no-ops)
            noop_actions = set()
            for prop in prev_props:
                noop = Action(f'noop({prop})', [], {prop}, {prop}, set())
                noop_actions.add(noop)
            
            all_level_actions = set(applicable_actions) | noop_actions
            
            # Detectar mutexes entre ações
            action_mutexes = self._compute_action_mutexes(all_level_actions, prev_mutexes)
            
            # Criar novo nível de proposições
            new_level = GraphplanLevel(i + 1)
            new_level.actions = all_level_actions
            new_level.action_mutexes = action_mutexes
            
            # Coletar todas as proposições resultantes e produtores
            for action in all_level_actions:
                for eff in action.add_effects:
                    new_level.propositions.add(eff)
                    new_level.prop_producers[eff].add(action)
            
            # Detectar mutexes entre proposições
            new_level.prop_mutexes = self._compute_prop_mutexes(new_level)
            
            self.levels.append(new_level)
            
            if self.debug:
                 print(f"[DEBUG] Nível {new_level.level}: {len(new_level.propositions)} props, {len(new_level.actions)} ações, {len(new_level.prop_mutexes)} p-mutex, {len(new_level.action_mutexes)} a-mutex")

            # Verificar se o objetivo é alcançável
            if goal_state.issubset(new_level.propositions):
                if not self._has_mutex_preconditions(goal_state, new_level.prop_mutexes):
                    if self.debug:
                        print(f"[DEBUG] Objetivos alcançados no Nível {new_level.level} sem mutex.")
                    return True, i + 1
            
            # Verificar estabilização
            if new_level.propositions == prev_props and new_level.prop_mutexes == prev_mutexes:
                if self.debug:
                    print(f"[DEBUG] Grafo estabilizou no Nível {new_level.level}. Fim da expansão.")
                return False, i + 1
        
        return False, max_levels

    def _has_mutex_preconditions(self, preconditions, prop_mutexes):
        """Verifica se há mutex entre um conjunto de proposições"""
        precond_list = list(preconditions)
        for i, p1 in enumerate(precond_list):
            for p2 in precond_list[i+1:]:
                if (p1, p2) in prop_mutexes or (p2, p1) in prop_mutexes:
                    return True
        return False

    def _compute_action_mutexes(self, actions, prev_prop_mutexes):
        """Detecta mutexes entre ações"""
        mutexes = set()
        actions_list = list(actions)
        
        for i, a1 in enumerate(actions_list):
            for a2 in actions_list[i+1:]:
                # Efeitos inconsistentes
                if a1.add_effects & a2.del_effects or a2.add_effects & a1.del_effects:
                    mutexes.add((a1, a2))
                # Interferência
                elif a1.del_effects & a2.preconditions or a2.del_effects & a1.preconditions:
                    mutexes.add((a1, a2))
                # Precondições mutuamente exclusivas
                elif self._has_mutex_preconditions(a1.preconditions | a2.preconditions, prev_prop_mutexes):
                     mutexes.add((a1, a2))
        
        return mutexes
    
    def _compute_prop_mutexes(self, level):
        """Detecta mutexes entre proposições"""
        mutexes = set()
        props_list = list(level.propositions)
        producers = level.prop_producers
        action_mutexes = level.action_mutexes
        
        for i, p1 in enumerate(props_list):
            for p2 in props_list[i+1:]:
                # Verificar se *todas* as combinações de produtores são mutex
                producers1 = producers[p1]
                producers2 = producers[p2]
                
                if not producers1 or not producers2:
                    continue # Impossível, mas seguro

                all_mutex = True
                for a1 in producers1:
                    for a2 in producers2:
                        if (a1, a2) not in action_mutexes and (a2, a1) not in action_mutexes:
                            all_mutex = False
                            break
                    if not all_mutex:
                        break
                
                if all_mutex:
                    mutexes.add((p1, p2))
        
        return mutexes
    
    def extract_plan(self, goals, level):
        """
        Extrai o plano recursivamente usando a lista de objetos levels.
        Cada nível é um GraphplanLevel com atributos:
            .props  -> conjunto de proposições
            .actions -> conjunto de ações
        """
        if level == 0:
            return []

        plan_level = []

        # Seleciona ações do nível anterior que alcançam algum goal deste nível
        for action in self.levels[level - 1].actions:
            if action.add_effects & goals:
                plan_level.append(action)

        # Sub-goals para o nível anterior
        sub_goals = set()
        for action in plan_level:
            sub_goals.update(action.preconditions)

        # Recursão para níveis anteriores
        plan_prev = self.extract_plan(sub_goals, level - 1)

        return plan_prev + plan_level


    def _search_solution(self, level, goals, memo):
        """Busca recursiva (backtracking) por um conjunto de ações"""
        memo_key = (level, goals)
        if memo_key in memo:
            return memo[memo_key]

        # Caso base: Nível 0.
        if level == 0:
            if goals.issubset(self.levels[0].propositions):
                return set() # Sucesso, plano vazio
            else:
                memo[memo_key] = None
                return None # Falha

        self.nodes_expanded += 1
        
        actions_at_level = self.levels[level].actions # Ações entre L-1 e L
        action_mutexes = self.levels[level].action_mutexes
        
        # Mapear objetivos para ações que os suportam
        supporters = defaultdict(list)
        for action in actions_at_level:
            for eff in action.add_effects:
                if eff in goals:
                    supporters[eff].append(action)
        
        # Verificar se algum objetivo não tem suporte
        if any(not supporters[goal] for goal in goals):
            memo[memo_key] = None
            return None

        # Chamar o resolvedor de conjunto de ações (backtracking)
        # CORREÇÃO: Removido o argumento de memoização 'memo' ({})
        selected_actions = self._find_action_set(list(goals), supporters, action_mutexes, set())
        
        if selected_actions is None:
            memo[memo_key] = None
            return None # Não foi possível encontrar um conjunto não-mutex

        # Se encontrou, coletar precondições e recursar
        prev_goals = set()
        for action in selected_actions:
            prev_goals.update(action.preconditions)
        
        prev_plan_actions = self._search_solution(level - 1, frozenset(prev_goals), memo)
        
        if prev_plan_actions is None:
            memo[memo_key] = None
            return None # Falha em encontrar o sub-plano
        
        if self.debug:
            print(f"[DEBUG] Level {level}, Goals: {goals}")
            for g in goals:
                print(f"  Suportado por: {supporters[g]}")

        # Sucesso
        solution = selected_actions | prev_plan_actions
        memo[memo_key] = solution
        return solution

    def _find_action_set(self, goals_to_achieve, supporters, mutexes, selected_actions): #, memo):
        """Encontra um conjunto de ações não-mutex que satisfaz 'goals_to_achieve'"""
        
        # CORREÇÃO: Lógica de memoização removida por ser falha
        # goals_key = frozenset(goals_to_achieve)
        if not goals_to_achieve:
            return set() # Sucesso
        
        # if goals_key in memo:
        #     return memo[goals_key]
        
        goal = goals_to_achieve[0]
        remaining_goals = goals_to_achieve[1:]
        
        for action in supporters[goal]:
            is_mutex = any((action, sel) in mutexes or (sel, action) in mutexes for sel in selected_actions)
            if is_mutex:
                continue 

            satisfied_by_this = action.add_effects & set(remaining_goals)
            new_remaining_goals = [g for g in remaining_goals if g not in satisfied_by_this]
            
            new_selected = selected_actions | {action}
            
            result = self._find_action_set(new_remaining_goals, supporters, mutexes, new_selected) #, memo)
            
            if result is not None:
                solution = {action} | result
                # memo[goals_key] = solution
                return solution
        
        if self.debug:
            print(f"[DEBUG] Tentando goal {goal} com actions {supporters[goal]}")
            print(f"  Selected so far: {selected_actions}")

        # memo[goals_key] = None
        return None
    
    def solve(self, init_state, goal_state, horizon=None):
        """
        Resolve o problema usando Graphplan.
        
        horizon: inteiro opcional, define limite máximo de níveis a expandir.
        Retorna:
            plan: lista de ações ou None
            horizon_found: nível onde os objetivos foram alcançados ou limite máximo
        """
        max_levels = horizon if horizon is not None else 20
        reachable, horizon_found = self.expand_graph(init_state, goal_state, max_levels=max_levels)
        
        if not reachable:
            return None, horizon_found
        
        plan = self.extract_plan(goal_state, horizon)
        return plan, horizon_found


# ================================================================
# DEFINIÇÃO DE DOMÍNIO (padronizada com STRIPS)
# ================================================================
def define_domain():
    """Define o domínio campus-logistics com parâmetros robustos"""
    planner = Graphplan() # Alterado de STRIPSPlanner
    
    # load-truck (Usa ?p, ?t, ?l)
    planner.add_action_schema(
        'load-truck',
        ['?p', '?t', '?l'],
        ['package', 'truck', 'location'],
        ['(package ?p)', '(truck ?t)', '(at ?p ?l)', '(at ?t ?l)'],
        ['(in ?p ?t)'],
        ['(at ?p ?l)']
    )
    
    # unload-truck (Usa ?p, ?t, ?l)
    planner.add_action_schema(
        'unload-truck',
        ['?p', '?t', '?l'],
        ['package', 'truck', 'location'],
        ['(package ?p)', '(truck ?t)', '(in ?p ?t)', '(at ?t ?l)'],
        ['(at ?p ?l)'],
        ['(in ?p ?t)']
    )
    
    # drive-truck (Usa ?t, ?from, ?to - Versão simplificada)
    planner.add_action_schema(
        'drive-truck',
        ['?t', '?from', '?to'],
        ['truck', 'location', 'location'],
        ['(truck ?t)', '(loc ?from)', '(loc ?to)', '(at ?t ?from)'],
        ['(at ?t ?to)'],
        ['(at ?t ?from)']
    )
    
    # load-airplane (Usa ?p, ?a, ?l)
    planner.add_action_schema(
        'load-airplane',
        ['?p', '?a', '?l'],
        ['package', 'airplane', 'location'],
        ['(package ?p)', '(airplane ?a)', '(airport ?l)', '(at ?p ?l)', '(at ?a ?l)'],
        ['(in ?p ?a)'],
        ['(at ?p ?l)']
    )
    
    # unload-airplane (Usa ?p, ?a, ?l)
    planner.add_action_schema(
        'unload-airplane',
        ['?p', '?a', '?l'],
        ['package', 'airplane', 'location'],
        ['(package ?p)', '(airplane ?a)', '(airport ?l)', '(in ?p ?a)', '(at ?a ?l)'],
        ['(at ?p ?l)'],
        ['(in ?p ?a)']
    )
    
    # fly-airplane (Usa ?a, ?from, ?to)
    planner.add_action_schema(
        'fly-airplane',
        ['?a', '?from', '?to'],
        ['airplane', 'location', 'location'],
        ['(airplane ?a)', '(airport ?from)', '(airport ?to)', '(at ?a ?from)'],
        ['(at ?a ?to)'],
        ['(at ?a ?from)']
    )

    # transfer-truck-to-airplane (Usa ?p, ?t, ?a, ?l)
    planner.add_action_schema(
        'transfer-truck-to-airplane',
        ['?p', '?t', '?a', '?l'],
        ['package', 'truck', 'airplane', 'location'],
        ['(package ?p)', '(truck ?t)', '(airplane ?a)', '(airport ?l)', 
         '(at ?t ?l)', '(at ?a ?l)', '(in ?p ?t)'],
        ['(in ?p ?a)'],
        ['(in ?p ?t)'] # Correção: O PDDL não tem 'not', apenas remove 'in ?p ?t'
    )

    # transfer-airplane-to-truck (Usa ?p, ?a, ?t, ?l)
    planner.add_action_schema(
        'transfer-airplane-to-truck',
        ['?p', '?a', '?t', '?l'],
        ['package', 'airplane', 'truck', 'location'],
        ['(package ?p)', '(truck ?t)', '(airplane ?a)', '(airport ?l)', 
         '(at ?t ?l)', '(at ?a ?l)', '(in ?p ?a)'],
        ['(in ?p ?t)'],
        ['(in ?p ?a)'] # Correção: O PDDL não tem 'not', apenas remove 'in ?p ?a'
    )
    
    return planner


def solve_problem(problem_file, debug=False):
    """Resolve um problema PDDL com Graphplan seguro para Unicode e horizonte incremental"""
    
    # Carrega o arquivo PDDL
    try:
        with open(problem_file, 'r', encoding='utf-8') as f:
            problem_text = f.read()
    except Exception:
        with open(problem_file, 'r') as f:
            problem_text = f.read()
    
    # Parse do problema
    objects, init, goal = PDDLParser.parse_problem(problem_text)
    
    # Cria planejador e configura
    planner = define_domain()
    planner.objects = objects
    planner.debug = debug
    
    print(f"\n{'='*60}")
    print(f"Resolvendo: {problem_file}")
    print(f"{'='*60}")
    print(f"Objetos: {len(objects)}")
    print(f"Estado inicial: {len(init)} predicados")
    print(f"Objetivo: {len(goal)} predicados")
    
    plan = None
    start_time = time.time()
    max_horizon = 50  # Limite máximo de horizonte para problemas grandes

    # Incremento de horizonte
    for horizon in range(1, max_horizon + 1):
        plan, horizon_found = planner.solve(init, goal, horizon=horizon)
        elapsed = time.time() - start_time

        if plan is not None:
            print(f"\n(v) SOLUCAO ENCONTRADA!")
            print(f"  Tempo: {elapsed:.4f}s")
            print(f"  Horizonte: {horizon_found}")
            print(f"  Nós de extração: {planner.nodes_expanded}")
            print(f"  Tamanho do plano: {len(plan)} ações")
            
            if not plan:
                print("\nObjetivo já satisfeito no estado inicial. Nenhuma ação necessária.")
            else:
                print(f"\nPlano:")
                for i, action in enumerate(plan, 1):
                    print(f"  {i}. {action}")
            break
        else:
            if debug:
                print(f"(x) Tentativa com horizonte {horizon} falhou.")

    if plan is None:
        print(f"\n(x) Nenhuma solucao encontrada até horizonte {max_horizon}")
        print(f"  Tempo: {elapsed:.4f}s")

    return plan, elapsed, horizon_found if plan else max_horizon

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Uso: python planner_graphplan.py <problem_file> [--debug]")
        print("Exemplo: python planner_graphplan.py problem1.pddl --debug")
        sys.exit(1)
    
    problem_file = sys.argv[1]
    debug = '--debug' in sys.argv
    solve_problem(problem_file, debug)
