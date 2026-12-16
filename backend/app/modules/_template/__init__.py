"""Template for a new feature module.

To add a module called `widgets`:
1. cp -r app/modules/_template app/modules/widgets
2. Replace `Item`/`items`/`template` with your names in each file.
3. Add "widgets" to MODULES in app/modules/__init__.py.
4. Import the models in alembic/env.py's model list, then
   `alembic revision --autogenerate -m "widgets tables"`.
5. Add an RLS policy for each new table in that migration (see core migration).
"""
