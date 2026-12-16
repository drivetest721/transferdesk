"""Private per-customer configuration file, synced into the existing mapping tables.

One JSON file (backend/customers.json, or the path in QBO_CUSTOMER_CONFIG_FILE) describes, per customer:
  - an optional Intuit app (client_id/client_secret/environment); omitted means
    the workspace app from backend/.env is used,
  - whether passive browser capture is allowed for that customer,
  - each company's QBO Realm ID and its local bank -> QBO account ID mappings.

Nothing here is hard-coded: companies and banks are resolved by their codes and
last four digits against the registry. The sync writes the same two tables the
UI writes (pending_bank_mappings for captured observations, qbo_bank_links for
posting), applies the same conflict rules and audits every change. Secrets are
never returned through the API or logged.
"""
import json
import os
import re
import uuid
import tempfile
from pathlib import Path
from sqlalchemy import select
from .database import customers,companies,accounts,pending_mappings,qbo_bank_links,qbo_connections
from .storage import now
from .audit import event

ENV_KEY='QBO_CUSTOMER_CONFIG_FILE'
LEGACY_ENV_KEY='QBO_CUSTOMER_CREDENTIALS_FILE'
REALM=re.compile(r'^\d{1,40}$')
QBO_ACCOUNT=re.compile(r'^\d{1,40}$')


class ConfigError(ValueError):
    pass


DEFAULT_PATH=Path(__file__).resolve().parents[1]/'customers.json'


def save_browser_mapping(db,company,bank,realm,qbo_id):
    """Persist a verified browser mapping in the configured customer file."""
    path=config_path()
    if path is None:return False
    if not REALM.fullmatch(realm) or not QBO_ACCOUNT.fullmatch(qbo_id):
        raise ConfigError('The customer file requires numeric realm and QBO account IDs.')
    try:raw=json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError) as exc:raise ConfigError('Customer configuration file could not be read or parsed.') from exc
    if not isinstance(raw,dict) or not isinstance(raw.get('customers'),dict):raise ConfigError('Customer configuration must contain a customers object.')
    customer=db.sa.execute(select(customers).where(customers.c.id==company['customer_id'])).mappings().one()
    key=next((key for key in raw['customers'] if key==customer['id'] or key.strip().casefold()==customer['name'].strip().casefold()),customer['id'])
    profile=raw['customers'].setdefault(key,{'pending_capture':True,'companies':{}})
    entries=profile.setdefault('companies',{})
    record=entries.setdefault(company['code'],{'realm_id':realm,'banks':[]})
    if record.get('realm_id')!=realm:raise ConfigError('The customer file has a different realm for this company.')
    banks=record.setdefault('banks',[])
    for item in banks:
        if item.get('last_four')==bank['last_four'] or item.get('qbo_account_id')==qbo_id:
            if item=={'last_four':bank['last_four'],'qbo_account_id':qbo_id}:return True
            raise ConfigError('The customer file already maps this bank or QBO account differently.')
    banks.append({'last_four':bank['last_four'],'qbo_account_id':qbo_id})
    normalize_customer(key,profile)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,prefix=path.name+'.',suffix='.tmp',delete=False) as out:
            temporary=Path(out.name);json.dump(raw,out,indent=2,ensure_ascii=False);out.write('\n');out.flush();os.fsync(out.fileno())
        os.replace(temporary,path)
    except OSError as exc:raise ConfigError('Customer configuration file could not be updated.') from exc
    finally:
        if temporary and temporary.exists():temporary.unlink()
    return True


def config_path():
    """Explicit setting, then the legacy setting, then backend/customers.json if present.
    'off' disables the file (used by the test suite)."""
    value=os.environ.get(ENV_KEY,'').strip()
    disabled=value.lower() in ('off','none','disabled')
    if value and not disabled:return Path(value)
    legacy=os.environ.get(LEGACY_ENV_KEY,'').strip()
    if legacy:return Path(legacy)
    if disabled:return None
    return DEFAULT_PATH if DEFAULT_PATH.is_file() else None


def load_config():
    """Return the parsed file, or None when no file is configured."""
    path=config_path()
    if path is None:return None
    try:raw=json.loads(path.read_text(encoding='utf-8'))
    except OSError as exc:raise ConfigError(f'Customer configuration file could not be read: {path}') from exc
    except ValueError as exc:raise ConfigError(f'Customer configuration file is not valid JSON: {exc}') from exc
    if not isinstance(raw,dict) or not isinstance(raw.get('customers'),dict):
        raise ConfigError('Customer configuration must be an object with a "customers" object.')
    return raw


def _text(value,label):
    if value is None:return ''
    if not isinstance(value,str):raise ConfigError(f'{label} must be text.')
    return value.strip()


def normalize_customer(key,profile):
    """Validate one customer entry. Accepts the older flat credentials format."""
    if not isinstance(profile,dict):raise ConfigError(f'Customer "{key}" must be an object.')
    intuit=profile.get('intuit')
    if intuit is None and any(k in profile for k in ('client_id','client_secret')):
        intuit={k:profile.get(k,'') for k in ('client_id','client_secret','environment')}
    if intuit is not None:
        if not isinstance(intuit,dict):raise ConfigError(f'Customer "{key}" intuit must be an object.')
        intuit={name:_text(intuit.get(name),f'Customer "{key}" intuit.{name}') for name in ('client_id','client_secret','environment')}
        if intuit['environment'] and intuit['environment'] not in ('sandbox','production'):
            raise ConfigError(f'Customer "{key}" intuit.environment must be sandbox or production.')
    capture=profile.get('pending_capture',False)
    if not isinstance(capture,bool):raise ConfigError(f'Customer "{key}" pending_capture must be true or false.')
    result={'key':key,'intuit':intuit,'pending_capture':capture,'companies':{}}
    raw_companies=profile.get('companies',{})
    if not isinstance(raw_companies,dict):raise ConfigError(f'Customer "{key}" companies must be an object keyed by company code.')
    realms=set()
    for code,company in raw_companies.items():
        if not isinstance(company,dict):raise ConfigError(f'Company "{code}" must be an object.')
        realm=_text(company.get('realm_id'),f'Company "{code}" realm_id')
        if not REALM.fullmatch(realm):raise ConfigError(f'Company "{code}" needs its numeric QBO realm_id (Company ID).')
        if realm in realms:raise ConfigError(f'Realm {realm} is listed for more than one company of customer "{key}".')
        realms.add(realm)
        banks=company.get('banks',[])
        if not isinstance(banks,list):raise ConfigError(f'Company "{code}" banks must be a list.')
        seen_local,seen_qbo,parsed=set(),set(),[]
        for bank in banks:
            if not isinstance(bank,dict):raise ConfigError(f'Company "{code}" bank entries must be objects.')
            last_four=_text(bank.get('last_four'),f'Company "{code}" bank last_four')
            qbo_id=_text(bank.get('qbo_account_id'),f'Company "{code}" bank qbo_account_id')
            if not re.fullmatch(r'\d{4}',last_four):raise ConfigError(f'Company "{code}": last_four must be the 4-digit local bank suffix.')
            if not QBO_ACCOUNT.fullmatch(qbo_id):raise ConfigError(f'Company "{code}" bank {last_four}: qbo_account_id must be the numeric QBO account ID.')
            if last_four in seen_local or qbo_id in seen_qbo:raise ConfigError(f'Company "{code}" repeats bank {last_four} or QBO account {qbo_id}.')
            seen_local.add(last_four);seen_qbo.add(qbo_id)
            parsed.append({'last_four':last_four,'qbo_account_id':qbo_id})
        oauth=company.get('oauth')
        if oauth is not None:
            if not isinstance(oauth,dict):raise ConfigError(f'Company "{code}" oauth must be an object.')
            allowed={'token_file','access_token','refresh_token','access_token_expires_at','refresh_token_expires_at','client_id','environment'}
            if set(oauth)-allowed:raise ConfigError(f'Company "{code}" oauth contains unsupported fields.')
            oauth={name:_text(value,f'Company "{code}" oauth.{name}') for name,value in oauth.items()}
            if oauth.get('token_file') and any(oauth.get(k) for k in ('access_token','refresh_token')):
                raise ConfigError(f'Company "{code}": choose token_file or inline tokens, not both.')
        result['companies'][code]={'realm_id':realm,'banks':parsed,**({'oauth':oauth} if oauth is not None else {})}
    return result


def _customer_lookup(db):
    rows=list(db.sa.execute(select(customers)).mappings())
    by_id={r['id']:r for r in rows};by_name={}
    for r in rows:by_name.setdefault(r['name'].strip().casefold(),[]).append(r)
    return by_id,by_name


def resolve_customer(db,key):
    by_id,by_name=_customer_lookup(db)
    if key in by_id:return by_id[key]
    found=by_name.get(key.strip().casefold(),[])
    if len(found)==1:return found[0]
    if len(found)>1:raise ConfigError(f'Customer name "{key}" is not unique; use the customer ID instead.')
    raise ConfigError(f'Customer "{key}" was not found in the customer registry.')


def profiles():
    """Validated customer profiles keyed by database customer ID (no DB writes)."""
    raw=load_config()
    if raw is None:return None
    return {key:normalize_customer(key,value) for key,value in raw['customers'].items()}


def profile_for(storage,customer_id):
    """The validated profile for one database customer ID, or None."""
    items=profiles()
    if items is None:return None
    with storage.connection() as db:
        for key,item in items.items():
            try:
                if resolve_customer(db,key)['id']==customer_id:return item
            except ConfigError:continue
    return None


STORAGE=None  # Set by create_app so name-keyed profiles can be resolved.


def profile_by_customer_id(customer_id):
    """Profile lookup for the credentials path. Matches by database ID or customer name."""
    items=profiles()
    if items is None:return None
    for item in items.values():
        if item['key']==customer_id:return item
    if STORAGE is None:return None
    return profile_for(STORAGE,customer_id)


def capture_customers(storage):
    """Customer IDs allowed for passive capture, or None when no file is configured."""
    items=profiles()
    if items is None:return None
    allowed=set()
    with storage.connection() as db:
        for key,item in items.items():
            if not item['pending_capture']:continue
            try:allowed.add(resolve_customer(db,key)['id'])
            except ConfigError:continue
    return allowed


def sync(storage,actor='config-sync',dry_run=False):
    """Apply the file to pending_bank_mappings and qbo_bank_links.

    Returns a report with 'applied', 'unchanged' and 'errors'. Entries with an
    error are skipped; other entries still apply. Existing mappings that conflict
    are never silently reassigned, matching the UI rules.
    """
    report={'file':str(config_path() or ''),'applied':[],'unchanged':[],'errors':[]}
    try:items=profiles()
    except ConfigError as exc:
        report['errors'].append(str(exc));return report
    if items is None:
        report['errors'].append(f'No customer configuration file is set ({ENV_KEY}).');return report
    try:
        _apply(storage,items,report,actor,dry_run)
    except _DryRun:pass
    return report


class _DryRun(Exception):
    pass


def _apply(storage,items,report,actor,dry_run):
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        for key,item in items.items():
            try:customer=resolve_customer(db,key)
            except ConfigError as exc:report['errors'].append(str(exc));continue
            for code,company in item['companies'].items():
                label=f'{customer["name"]}/{code}'
                co=db.sa.execute(select(companies).where(companies.c.code==code)).mappings().first()
                if not co:report['errors'].append(f'{label}: company code not found.');continue
                if co['customer_id']!=customer['id']:report['errors'].append(f'{label}: company belongs to a different customer.');continue
                realm=company['realm_id']
                configured=json.loads(co.get('details') or '{}').get('qbo_realm_id')
                connection=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==co['id'])).mappings().first()
                if configured and configured!=realm:report['errors'].append(f'{label}: realm {realm} differs from the company setting {configured}.');continue
                if connection and connection['realm_id']!=realm:
                    report['errors'].append(f'{label}: realm {realm} differs from the connected QBO company {connection["realm_id"]}. Reconnect or correct the file.');continue
                other=db.sa.execute(select(pending_mappings).where(pending_mappings.c.realm_id==realm,pending_mappings.c.company_id!=co['id'])).first()
                if other:report['errors'].append(f'{label}: realm {realm} is already mapped to another company.');continue
                own_realms={r for r in db.sa.execute(select(pending_mappings.c.realm_id).where(pending_mappings.c.company_id==co['id'])).scalars()}
                if own_realms-{realm}:report['errors'].append(f'{label}: company already has pending mappings for realm {sorted(own_realms)[0]}.');continue
                for bank_cfg in company['banks']:
                    blabel=f'{label}/{bank_cfg["last_four"]}->QBO {bank_cfg["qbo_account_id"]}'
                    bank=db.sa.execute(select(accounts).where(accounts.c.company_id==co['id'],accounts.c.last_four==bank_cfg['last_four'])).mappings().first()
                    if not bank:report['errors'].append(f'{blabel}: local bank not found.');continue
                    if bank['account_type']!='Bank' or bank['status']!='active':report['errors'].append(f'{blabel}: local account is not an active Bank.');continue
                    changed=False
                    # Captured-observation mapping (immutable once created).
                    pm=db.sa.execute(select(pending_mappings).where(pending_mappings.c.bank_account_id==bank['id'])).mappings().first()
                    clash=db.sa.execute(select(pending_mappings).where(pending_mappings.c.realm_id==realm,pending_mappings.c.qbo_bank_account_id==bank_cfg['qbo_account_id'])).mappings().first()
                    target=(co['id'],bank['id'],realm,bank_cfg['qbo_account_id'])
                    if pm and (pm['company_id'],pm['bank_account_id'],pm['realm_id'],pm['qbo_bank_account_id'])!=target or clash and clash['bank_account_id']!=bank['id']:
                        report['errors'].append(f'{blabel}: conflicts with an existing pending mapping; existing provenance is not reassigned.');continue
                    # Validate both destinations before writing either mapping.
                    link=db.sa.execute(select(qbo_bank_links).where(qbo_bank_links.c.company_id==co['id'],qbo_bank_links.c.bank_account_id==bank['id'])).mappings().first()
                    taken=db.sa.execute(select(qbo_bank_links).where(qbo_bank_links.c.company_id==co['id'],qbo_bank_links.c.qbo_account_id==bank_cfg['qbo_account_id'])).mappings().first()
                    if link and link['qbo_account_id']!=bank_cfg['qbo_account_id'] or taken and taken['bank_account_id']!=bank['id']:
                        report['errors'].append(f'{blabel}: conflicts with an existing QBO bank link; change it on the QBO connection page first.');continue
                    if not pm:
                        value={'id':uuid.uuid4().hex,'company_id':co['id'],'bank_account_id':bank['id'],'realm_id':realm,'qbo_bank_account_id':bank_cfg['qbo_account_id'],'created':now()}
                        if not dry_run:
                            db.sa.execute(pending_mappings.insert().values(**value))
                            event(db,'pending_bridge.bank_mapped','bank_account',bank['id'],after=value,details={'source':'customer_config','actor':actor})
                        changed=True
                    # Posting bank link.
                    if not link:
                        if not dry_run:
                            db.sa.execute(qbo_bank_links.insert().values(company_id=co['id'],qbo_account_id=bank_cfg['qbo_account_id'],bank_account_id=bank['id'],updated=now()))
                            event(db,'qbo.bank_mapped','company',co['id'],after={'qbo_account_id':bank_cfg['qbo_account_id'],'bank_account_id':bank['id']},details={'source':'customer_config','actor':actor})
                        changed=True
                    report['applied' if changed else 'unchanged'].append(blabel)
                    if not bank['ownership_verified']:report['errors'].append(f'{blabel}: mapped, but bank ownership is not verified; passive capture stays blocked until a Manager verifies it.')
        if dry_run:raise _DryRun()  # Roll back: report only.
