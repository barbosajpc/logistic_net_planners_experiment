"""
Planejador SATPlan com codificação CNF e SAT solver
"""
import time
import re
from typing import List, Set, Tuple, Dict
from itertools import combinations
from collections import defaultdict
import sys
sys.setrecursionlimit(5000)  # ou mais, dependendo do tamanho do problema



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
    """Representa uma ação ground (versão SATPlan com hash)"""
    
    def __init__(self, name, params, preconditions, add_effects, del_effects):
        self.name = name
        self.params = params
        self.preconditions = frozenset(preconditions)
        self.add_effects = frozenset(add_effects)
        self.del_effects = frozenset(del_effects)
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


class SimpleSATSolver:
    """SAT solver DPLL simplificado (Mantido como está)"""
    
    def __init__(self):
        self.clauses = []
        self.variables = set()
    
    def add_clause(self, clause):
        """Adiciona uma cláusula (lista de literais)"""
        self.clauses.append(clause)
        for lit in clause:
            self.variables.add(abs(lit))
    
    def solve(self):
        """Resolve o problema SAT usando DPLL"""
        assignment = {}
        return self._dpll(self.clauses.copy(), assignment)
    
    def _dpll(self, clauses, assignment):
        """Algoritmo DPLL"""
        clauses, assignment = self._simplify(clauses, assignment)
        
        if [] in clauses:
            return None
        if not clauses:
            return assignment
        
        unit_lit = self._find_unit_clause(clauses)
        if unit_lit:
            var = abs(unit_lit)
            val = unit_lit > 0
            new_assignment = assignment.copy()
            new_assignment[var] = val
            return self._dpll(clauses, new_assignment)
        
        pure_lit = self._find_pure_literal(clauses, assignment)
        if pure_lit:
            var = abs(pure_lit)
            val = pure_lit > 0
            new_assignment = assignment.copy()
            new_assignment[var] = val
            return self._dpll(clauses, new_assignment)
        
        unassigned = self.variables - set(assignment.keys())
        if not unassigned:
            return assignment
        
        var = next(iter(unassigned))
        
        new_assignment = assignment.copy()
        new_assignment[var] = True
        result = self._dpll(clauses, new_assignment)
        if result is not None:
            return result
        
        new_assignment = assignment.copy()
        new_assignment[var] = False
        return self._dpll(clauses, new_assignment)
    
    def _simplify(self, clauses, assignment):
        """Simplifica cláusulas dado uma atribuição parcial"""
        simplified_clauses = []
        new_assignment = assignment.copy()
        
        i = 0
        while i < len(clauses):
            clause = clauses[i]
            new_clause = []
            satisfied = False
            
            for lit in clause:
                var = abs(lit)
                if var in new_assignment:
                    if (lit > 0 and new_assignment[var]) or (lit < 0 and not new_assignment[var]):
                        satisfied = True
                        break
                else:
                    new_clause.append(lit)
            
            if not satisfied:
                if not new_clause:
                    return [[]], new_assignment # Contradição
                simplified_clauses.append(new_clause)
            
            i += 1
        
        return simplified_clauses, new_assignment
    
    def _find_unit_clause(self, clauses):
        """Encontra literal unitário"""
        for clause in clauses:
            if len(clause) == 1:
                return clause[0]
        return None
    
    def _find_pure_literal(self, clauses, assignment):
        """Encontra literal puro"""
        literals = {}
        for clause in clauses:
            for lit in clause:
                var = abs(lit)
                if var not in assignment:
                    if var not in literals:
                        literals[var] = 0
                    if lit > 0:
                        literals[var] |= 1 # bit 0 para positivo
                    else:
                        literals[var] |= 2 # bit 1 para negativo
        
        for var, polarity in literals.items():
            if polarity == 1:
                return var # Puro positivo
            elif polarity == 2:
                return -var # Puro negativo
        return None


class SATPlan:
    """Planejador SATPlan"""
    
    def __init__(self):
        self.action_schemas = []
        self.objects = {}
        self.prop_to_var = {}
        self.action_to_var = {}
        self.var_counter = 1
        self.num_clauses = 0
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
        
        if self.debug:
             print(f"[DEBUG] Total de ações ground: {len(grounded)}")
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
    
    def get_prop_var(self, prop, time):
        """Obtém variável SAT para proposição em tempo t"""
        key = (prop, time)
        if key not in self.prop_to_var:
            self.prop_to_var[key] = self.var_counter
            self.var_counter += 1
        return self.prop_to_var[key]
    
    def get_action_var(self, action, time):
        """Obtém variável SAT para ação em tempo t"""
        key = (action.signature, time)
        if key not in self.action_to_var:
            self.action_to_var[key] = self.var_counter
            self.var_counter += 1
        return self.action_to_var[key]
    
    def encode_problem(self, init_state, goal_state, horizon):
        """Codifica problema em CNF"""
        solver = SimpleSATSolver()
        self.prop_to_var = {}
        self.action_to_var = {}
        self.var_counter = 1
        
        actions = self.ground_actions()
        all_props = set(init_state) | goal_state
        for action in actions:
            all_props.update(action.preconditions)
            all_props.update(action.add_effects)
            all_props.update(action.del_effects)
        
        if self.debug:
            print(f"[DEBUG] Total de proposições únicas: {len(all_props)}")

        # Estado inicial (t=0)
        for prop in all_props:
            var = self.get_prop_var(prop, 0)
            if prop in init_state:
                solver.add_clause([var])
            else:
                solver.add_clause([-var])
        
        # Codificação para cada passo de tempo
        for t in range(horizon):
            # Precondições das ações
            for action in actions:
                action_var = self.get_action_var(action, t)
                for prec in action.preconditions:
                    prec_var = self.get_prop_var(prec, t)
                    solver.add_clause([-action_var, prec_var])
            
            # Efeitos das ações
            for action in actions:
                action_var = self.get_action_var(action, t)
                for eff in action.add_effects:
                    eff_var = self.get_prop_var(eff, t + 1)
                    solver.add_clause([-action_var, eff_var])
                for eff in action.del_effects:
                    eff_var = self.get_prop_var(eff, t + 1)
                    solver.add_clause([-action_var, -eff_var])
            
            # Frame axioms (explicação de mudanças)
            for prop in all_props:
                prop_t = self.get_prop_var(prop, t)
                prop_t1 = self.get_prop_var(prop, t + 1)
                
                # Se prop é verdadeiro em t+1, alguma ação o adicionou ou ele persistiu
                adders = [self.get_action_var(a, t) for a in actions if prop in a.add_effects]
                persist_clause = [prop_t] # Cláusula de persistência
                
                # (prop_t+1 -> (adder1_t V ... V prop_t))
                # (~prop_t+1 V adder1_t V ... V prop_t)
                solver.add_clause([-prop_t1] + adders + persist_clause)

                # Se prop é falso em t+1, alguma ação o removeu OU ele já era falso
                deleters = [self.get_action_var(a, t) for a in actions if prop in a.del_effects]
                non_persist_clause = [-prop_t] # Cláusula de não-persistência
                
                # (~prop_t+1 -> (deleter1_t V ... V ~prop_t))
                # (prop_t+1 V deleter1_t V ... V ~prop_t)
                solver.add_clause([prop_t1] + deleters + non_persist_clause)
            
            # Adicionar cláusulas de exclusão mútua de ações (opcional, mas ajuda)
            # Simplificação: Pelo menos uma ação deve ocorrer? Não necessariamente.
            # Simplificação: No máximo uma ação? Muito complexo.
            # Vamos pular mutex por enquanto, o DPLL é muito lento de qualquer forma.

        # Estado objetivo (t=horizon)
        for goal_prop in goal_state:
            goal_var = self.get_prop_var(goal_prop, horizon)
            solver.add_clause([goal_var])
        
        self.num_clauses = len(solver.clauses)
        return solver, actions
    
    def extract_plan(self, assignment, actions, horizon):
        """Extrai plano da atribuição SAT"""
        plan = []
        for t in range(horizon):
            for action in actions:
                key = (action.signature, t)
                if key in self.action_to_var:
                    var = self.action_to_var[key]
                    if var in assignment and assignment[var]:
                        plan.append(action)
        return plan
    
    def solve(self, init_state, goal_state, max_horizon=10):
        """Resolve o problema com horizonte incremental"""
        for horizon in range(1, max_horizon + 1):
            if self.debug:
                print(f"[DEBUG] ----- HORIZONTE {horizon} -----")
            print(f"  Tentando horizonte {horizon}...", end=' ')
            
            solver, actions = self.encode_problem(init_state, goal_state, horizon)
            
            print(f"({self.var_counter-1} vars, {self.num_clauses} cláusulas)")
            
            if self.debug:
                print(f"[DEBUG] Invocando SAT solver...")

            start_solve_time = time.time()
            assignment = solver.solve()
            solve_elapsed = time.time() - start_solve_time
            
            if self.debug:
                print(f"[DEBUG] SAT solver concluído em {solve_elapsed:.4f}s. Resultado: {'SAT' if assignment else 'UNSAT'}")

            if assignment is not None:
                plan = self.extract_plan(assignment, actions, horizon)
                return plan, horizon, self.var_counter - 1, self.num_clauses
        
        return None, max_horizon, 0, 0


# ================================================================
# DEFINIÇÃO DE DOMÍNIO (padronizada com STRIPS)
# ================================================================
def define_domain():
    """Define o domínio campus-logistics com parâmetros robustos"""
    planner = SATPlan() # Alterado de STRIPSPlanner
    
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
        ['(in ?p ?t)']
    )

    # transfer-airplane-to-truck (Usa ?p, ?a, ?t, ?l)
    planner.add_action_schema(
        'transfer-airplane-to-truck',
        ['?p', '?a', '?t', '?l'],
        ['package', 'airplane', 'truck', 'location'],
        ['(package ?p)', '(truck ?t)', '(airplane ?a)', '(airport ?l)', 
         '(at ?t ?l)', '(at ?a ?l)', '(in ?p ?a)'],
        ['(in ?p ?t)'],
        ['(in ?p ?a)']
    )
    
    return planner


def solve_problem(problem_file, debug=False, timeout=600):
    """Resolve um problema PDDL com limite de tempo em segundos (default 600s)"""
    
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
    print(f"\nBusca incremental por horizonte (timeout={timeout}s):")
    
    start_time = time.time()
    plan = None
    horizon_tested = 0
    
    for horizon in range(1, 100):  # Limite grande de horizonte
        if debug:
            print(f"[DEBUG] Tentativa com horizonte {horizon}...")
        
        # Verifica timeout
        if time.time() - start_time > timeout:
            print(f"\n(x) TIMEOUT: {timeout}s excedido")
            break
        
        plan, h, num_vars, num_clauses = planner.solve(init, goal, max_horizon=horizon)
        horizon_tested = horizon
        
        if plan is not None:
            elapsed = time.time() - start_time
            print("\n(v) SOLUCAO ENCONTRADA!")
            print(f"  Tempo: {elapsed:.4f}s")
            print(f"  Horizonte: {h}")
            print(f"  Variáveis: {num_vars}")
            print(f"  Cláusulas: {num_clauses}")
            print(f"  Tamanho do plano: {len(plan)} ações")
            print(f"\nPlano:")
            for i, action in enumerate(plan, 1):
                print(f"  {i}. {action}")
            return plan, elapsed, h
    
    elapsed = time.time() - start_time
    print(f"\n(x) Nenhuma solução encontrada após {horizon_tested} horizontes em {elapsed:.4f}s")
    return None, elapsed, horizon_tested



if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Uso: python planner_sat.py <problem_file> [--debug]")
        print("Exemplo: python planner_sat.py problem1.pddl --debug")
        sys.exit(1)
    
    problem_file = sys.argv[1]
    debug = '--debug' in sys.argv
    solve_problem(problem_file, debug)
