"""
Planejador STRIPS com busca em largura (BFS) - VERSÃO CORRIGIDA
"""
import time
from collections import deque
from typing import List, Set, Tuple, Dict
import re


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
    """Representa uma ação STRIPS"""
    
    def __init__(self, name, params, preconditions, add_effects, del_effects):
        self.name = name
        self.params = params
        self.preconditions = frozenset(preconditions)
        self.add_effects = frozenset(add_effects)
        self.del_effects = frozenset(del_effects)
    
    def is_applicable(self, state):
        """Verifica se a ação é aplicável no estado"""
        return all(prec in state for prec in self.preconditions)
    
    def apply(self, state):
        """Aplica a ação no estado"""
        new_state = state.copy()
        new_state -= self.del_effects
        new_state |= self.add_effects
        return new_state
    
    def __str__(self):
        return f"{self.name}({', '.join(self.params)})"
    
    def __repr__(self):
        return str(self)


class STRIPSPlanner:
    """Planejador STRIPS usando BFS"""
    
    def __init__(self):
        self.actions = []
        self.objects = {}
        self.nodes_expanded = 0
        self.debug = False
    
    def add_action_schema(self, name, param_names, param_types, preconditions, add_effects, del_effects):
        """Adiciona um esquema de ação com nomes de parâmetros explícitos"""
        self.actions.append({
            'name': name,
            'param_names': param_names,  # ['?p', '?t', '?l']
            'param_types': param_types,  # ['package', 'truck', 'location']
            'preconditions': preconditions,
            'add_effects': add_effects,
            'del_effects': del_effects
        })
    
    def ground_actions(self):
        """Gera todas as ações concretas (grounding)"""
        grounded = []
        
        for schema in self.actions:
            param_combinations = self._generate_param_combinations(schema['param_types'])
            
            for params in param_combinations:
                # Criar mapeamento de nomes de parâmetros para valores
                param_map = {schema['param_names'][i]: params[i] for i in range(len(params))}
                
                # Substituir parâmetros nas precondições e efeitos
                preconds = set()
                for prec_template in schema['preconditions']:
                    prec = self._substitute_params_by_name(prec_template, param_map)
                    preconds.add(prec)
                
                add_effs = set()
                for eff_template in schema['add_effects']:
                    eff = self._substitute_params_by_name(eff_template, param_map)
                    add_effs.add(eff)
                
                del_effs = set()
                for eff_template in schema['del_effects']:
                    eff = self._substitute_params_by_name(eff_template, param_map)
                    del_effs.add(eff)
                
                action = Action(schema['name'], params, preconds, add_effs, del_effs)
                grounded.append(action)
                
                # Debug: mostrar primeiras ações de cada tipo
                if self.debug and len(grounded) <= 3:
                    print(f"[DEBUG] Ação ground #{len(grounded)}: {action}")
                    print(f"  Param map: {param_map}")
                    print(f"  Precondições: {preconds}")
        
        return grounded
    
    def _generate_param_combinations(self, param_types):
        """Gera todas as combinações válidas de objetos para os parâmetros"""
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
        """Substitui parâmetros por objetos concretos usando mapeamento de nomes"""
        result = template
        
        # Ordenar por tamanho decrescente para evitar
        # que "?to" seja substituído dentro de "?from"
        sorted_params = sorted(param_map.items(), key=lambda x: len(x[0]), reverse=True)
        
        for param_name, param_value in sorted_params:
            # Substitui todos os ?param pelo valor
            result = result.replace(param_name, param_value)
        return result

    
    def search(self, init_state, goal_state):
        """Busca em largura (BFS)"""
        self.nodes_expanded = 0
        grounded_actions = self.ground_actions()
        
        if self.debug:
            print(f"\n[DEBUG] Total de ações ground: {len(grounded_actions)}")
            print(f"[DEBUG] Estado inicial: {init_state}")
            print(f"[DEBUG] Objetivo: {goal_state}")
        
        queue = deque([(frozenset(init_state), [])])
        visited = {frozenset(init_state)}
        
        if goal_state.issubset(init_state):
            return [], 0
        
        while queue:
            state, plan = queue.popleft()
            self.nodes_expanded += 1
            
            if self.debug and self.nodes_expanded <= 5:
                print(f"\n[DEBUG] Nó {self.nodes_expanded}, Plano até aqui: {[str(a) for a in plan]}")
                print(f"[DEBUG] Estado atual: {state}")
            
            if goal_state.issubset(state):
                return plan, self.nodes_expanded
            
            applicable_actions_this_node = []
            for action in grounded_actions:
                if action.is_applicable(state):
                    applicable_actions_this_node.append(action)
                    new_state = action.apply(state)
                    new_state_frozen = frozenset(new_state)
                    
                    if new_state_frozen not in visited:
                        visited.add(new_state_frozen)
                        queue.append((new_state_frozen, plan + [action]))

            if self.debug and self.nodes_expanded <= 5:
                print(f"[DEBUG] Ações aplicáveis: {len(applicable_actions_this_node)}")
                for a in applicable_actions_this_node:
                    print(f"  - {a}")

        return None, self.nodes_expanded


# ================================================================
# CORREÇÃO PRINCIPAL: Esta função agora corresponde ao NOVO domain.pddl
# ================================================================
def define_domain():
    """Define o domínio campus-logistics com parâmetros robustos"""
    planner = STRIPSPlanner()
    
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

    # ================================================================
    # AÇÕES NOVAS ADICIONADAS
    # ================================================================

    # transfer-truck-to-airplane (Usa ?p, ?t, ?a, ?l)
    planner.add_action_schema(
        'transfer-truck-to-airplane',
        ['?p', '?t', '?a', '?l'],
        ['package', 'truck', 'airplane', 'location'],
        ['(package ?p)', '(truck ?t)', '(airplane ?a)', '(airport ?l)', 
         '(at ?t ?l)', '(at ?a ?l)', '(in ?p ?t)'],
        ['(in ?p ?a)'],
        ['(not (in ?p ?t))'] # O PDDL original não tinha 'not', mas é implícito
    )

    # transfer-airplane-to-truck (Usa ?p, ?a, ?t, ?l)
    planner.add_action_schema(
        'transfer-airplane-to-truck',
        ['?p', '?a', '?t', '?l'],
        ['package', 'airplane', 'truck', 'location'],
        ['(package ?p)', '(truck ?t)', '(airplane ?a)', '(airport ?l)', 
         '(at ?t ?l)', '(at ?a ?l)', '(in ?p ?a)'],
        ['(in ?p ?t)'],
        ['(not (in ?p ?a))'] # O PDDL original não tinha 'not', mas é implícito
    )
    
    return planner


def solve_problem(problem_file, debug=False):
    """Resolve um problema PDDL"""
    
    # Adicionado 'encoding' para robustez
    try:
        with open(problem_file, 'r', encoding='utf-8') as f:
            problem_text = f.read()
    except Exception:
        with open(problem_file, 'r') as f:
            problem_text = f.read()

    
    objects, init, goal = PDDLParser.parse_problem(problem_text)
    
    planner = define_domain()
    planner.objects = objects
    planner.debug = debug
    
    print(f"\n{'='*60}")
    print(f"Resolvendo: {problem_file}")
    print(f"{'='*60}")
    print(f"Objetos: {len(objects)}")
    print(f"Estado inicial: {len(init)} predicados")
    print(f"Objetivo: {len(goal)} predicados")
    
    start_time = time.time()
    plan, nodes = planner.search(init, goal)
    elapsed = time.time() - start_time
    
    if plan is not None:
        print("\n(v) SOLUCAO ENCONTRADA!")
        print(f"  Tempo: {elapsed:.4f}s")
        print(f"  Nós expandidos: {nodes}")
        print(f"  Tamanho do plano: {len(plan)} ações")
        print(f"\nPlano:")
        for i, action in enumerate(plan, 1):
            print(f"  {i}. {action}")
    else:
        print(f"\n✗ Nenhuma solucao encontrada")
        print(f"  Tempo: {elapsed:.4f}s")
        print(f"  Nós expandidos: {nodes}")
    
    return plan, elapsed, nodes


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Uso: python planner_strips.py <problem_file> [--debug]")
        print("Exemplo: python planner_strips.py problem1.pddl --debug")
        sys.exit(1)
    
    problem_file = sys.argv[1]
    debug = '--debug' in sys.argv
    solve_problem(problem_file, debug)

