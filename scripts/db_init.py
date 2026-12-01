#!/usr/bin/env python3

""" db_migrate.py
Generates the database schema for all db models
- Initializes Users, Sections, and UserSections tables.
- Imports data from the old database to the new database.

Usage: Run from the terminal as such:

Goto the scripts directory:
> cd scripts; ./db_migrate.py

Or run from the root of the project:
> scripts/db_migrate.py

General Process outline:
0. Warning to the user.
1. Old data extraction.  An API has been created in the old project ...
  - Extract Data: retrieves data from the specified tables in the old database.
  - Transform Data: the API to JSON format understood by the new project.
2. New schema.  The schema is created in "this" new database.
3. Load Data: The bulk load API in "this" project inserts the data using required business logic.

"""
import shutil
import sys
import os

# Add the directory containing main.py to the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
# Import application object
from __init__ import app
app.config['SKIP_DATABASE_VERSION_CHECK'] = True   # main.py: no 'database is behind' warning, this rebuilds it
import db_schema
from main import app, db, seed_data


# Backup the old database
def backup_database(db_uri, backup_uri):
    """Backup the current database. Returns True when a rollback point exists."""
    if backup_uri:
        db_path = db_uri.replace('sqlite:///', 'instance/')
        backup_path = backup_uri.replace('sqlite:///', 'instance/')
        shutil.copyfile(db_path, backup_path)
        print(f"Database backed up to {backup_path}")
        return True

    # No backup_uri means production MySQL.
    return db_schema.backup_mysql(db.engine.url) is not None

# Main extraction and loading process
def main():
    
    # Step 0: Warning to the user and backup table
    with app.app_context():
        try:
            # Step 3: Build New schema
            # Check if the database has any tables
            inspector = db.inspect(db.engine)
            # main.py creates the (empty) feature override, kit and permission tables on import; they
            # alone do not mean there is data to lose.
            tables = [t for t in inspector.get_table_names() if t not in db_schema.SELF_CREATED + ('alembic_version',)]
            
            if tables:
                print("Warning, you are about to lose all data in the database!")
                if os.getenv('FORCE_YES') == 'true':
                    response = 'y'
                else:
                    print("Do you want to continue? (y/n)")
                    response = input()
                if response.lower() != 'y':
                    print("Exiting without making changes.")
                    sys.exit(0)

                # Backup the old database. Only when it has data: demanding a backup of an empty one stopped the
                # first start with MySQL in Docker, whose image has no mysqldump.
                backed_up = backup_database(
                    app.config['SQLALCHEMY_DATABASE_URI'],
                    app.config['SQLALCHEMY_BACKUP_URI'],
                )
                if not backed_up and os.getenv('ALLOW_NO_BACKUP') != 'true':
                    print("\nRefusing to drop the database without a rollback point.")
                    print("Fix the backup above, or set ALLOW_NO_BACKUP=true to override.")
                    sys.exit(1)

        except Exception as e:
            print(f"An error occurred: {e}")
            sys.exit(1)
        
    # Step 1: Build New schema and create test data 
    try:
        with app.app_context():
            # Disable foreign key checks for MySQL (no effect on SQLite)
            if db.engine.url.drivername in ['mysql', 'mysql+pymysql']:
                db.session.execute(db.text('SET FOREIGN_KEY_CHECKS=0;'))
                db.session.commit()
            
            # Drop all the tables defined in the project
            db.drop_all()
            print("All tables dropped.")
            
            # Re-enable foreign key checks for MySQL
            if db.engine.url.drivername in ['mysql', 'mysql+pymysql']:
                db.session.execute(db.text('SET FOREIGN_KEY_CHECKS=1;'))
                db.session.commit()
            
            # Create all tables -- for every feature, not only the enabled ones. Tables are
            # cheap and empty, core tables have foreign keys/relationships to feature tables
            # (e.g. users <-> user_personas), and turning a feature on later then needs no
            # migration. Only the seed data below depends on the kit.
            db.create_all()
            print("All tables created.")
            db_schema.stamp(db.engine)   # these tables are the newest version: later releases upgrade from here
            
            # Seed data for enabled features only (kits/catalog.json 'seed' entries)
            import features
            print(f"Seeding kit '{features.kit_name()}': {', '.join(features.enabled_features())}")
            seed_data(accounts=True)  # test data (a plain function: the generate_data click command would exit)
            
    except Exception as e:
        print(f"An error occurred: {e}")
        sys.exit(1)
    
    # Log success 
    print("Database initialized!")
 
if __name__ == "__main__":
    main()