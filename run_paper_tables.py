"""Redraw the paper's tables (the four authored SI tables and the three calculated summary tables) from tables, with no model task and no solve.

    python run_paper_tables.py

A variant of run_ngfs_pnas.py in the same project: it builds only the paper_tables task, so no model task's setup
runs and no model data is read; only stack_root needs filling in <project>/input/ngfs_pnas_machine_parameters.csv.
p.paper_data_source chooses the tables:
  - 'supplied' (as below): the tables bundled with this repository (paper_figures/data, paper_tables/authored),
    which hold the earlier specification (unstressed clean arm) the 20261104 manuscript reports;
  - 'computed': the tables a completed run_ngfs_pnas.py wrote in this project (the seven GDP tables and the S6-S8
    extraction outputs), which adds SI Tables S6-S8 to the three calculated summaries.
The output goes to intermediate/paper_tables/<source>/, beside what the full run writes.
"""
import ngfs_pnas_helpers
if __name__ == '__main__':
    ngfs_pnas_helpers.require_pinned_stack()

import hazelbean as hb

import ngfs_pnas_tasks


def build_task_tree(p):
    """Only the paper_tables task; the tables it reads are not recomputed."""
    p.paper_tables_task = p.add_task(ngfs_pnas_tasks.paper_tables)


def run_project(p):
    """Build the tree, skip what the caller listed, execute."""
    build_task_tree(p)
    p.skip_tasks(p.tasks_to_skip)
    p.execute()
    return p


if __name__ == '__main__':
    p = hb.ProjectFlow(project_dir=ngfs_pnas_helpers.project_dir_for(ngfs_pnas_helpers.PROJECT_NAME), run_mode='check')
    p.paper_data_source = 'supplied'
    run_project(p)
