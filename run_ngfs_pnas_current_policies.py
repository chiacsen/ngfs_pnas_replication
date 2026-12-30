"""Current Policies only: the full run's task tree on four production rows, plus Current Policies GDP tables.

    python run_ngfs_pnas_current_policies.py

A shorter demonstration for reviewers. It does NOT produce the paper's results. It runs, all global: the 2023 initial
solve, the baseline, current_policies and noclimate (just_cc), SEALS, the five ES services, current_policies' just_es
and just_es_clean passes, extraction, and current_policies_gdp. It leaves out the other seven scenarios, the ES10/20/30
stress chains (their shocks are exported, not solved), the model report and the paper tasks. The project is
<repository parent>/projects/ngfs_pnas_current_policies. README.md ("One scenario") says what is checked.
"""
import ngfs_pnas_helpers
PROJECT_NAME = 'ngfs_pnas_current_policies'
if __name__ == '__main__':
    ngfs_pnas_helpers.require_pinned_stack(project_name=PROJECT_NAME, required=('stack_root', 'base_data_dir'))

import run_ngfs_pnas
import ngfs_pnas_tasks


def build_task_tree(p):
    """The full run's tree, then the Current Policies GDP tables and figure."""
    run_ngfs_pnas.build_task_tree(p)
    p.current_policies_gdp_task = p.add_task(ngfs_pnas_tasks.current_policies_gdp)


if __name__ == '__main__':
    p = run_ngfs_pnas.create_project(project_name=PROJECT_NAME)
    p.build_task_tree = build_task_tree
    p.scenario_rows_kept = ngfs_pnas_helpers.CURRENT_POLICIES_ROWS
    p.tasks_to_skip = list(ngfs_pnas_helpers.ALL_SCENARIO_TASKS)
    run_ngfs_pnas.run_project(p)
