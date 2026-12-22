"""本机独立 MySQL 实例。测试和工作区使用不同的数据目录、端口和账户。"""
import contextlib,json,secrets,subprocess,time
from pathlib import Path
from dotenv import dotenv_values
import pymysql
HERE=Path(__file__).resolve().parent
class Store:
    def __init__(self,test=False):
        suffix='_test' if test else ''
        self.data=HERE/('mysql_zh'+suffix)
        self.env=HERE/('.env.test' if test else '.env')
        self.db='zh_news'+suffix
        self.user='zh_runner'+suffix
        self.port=33794 if test else 33795
        if not self.env.exists():
            template=(HERE/'.env.example').read_text().replace('33795',str(self.port)).replace('zh_news',self.db).replace('zh_runner',self.user)
            with self.env.open('x') as f:f.write(template.replace('MYSQL_PASSWORD=', 'MYSQL_PASSWORD='+secrets.token_hex(24)))
        cfg=dotenv_values(self.env)
        if (cfg['MYSQL_HOST'],int(cfg['MYSQL_PORT']),cfg['MYSQL_DATABASE'],cfg['MYSQL_USER'])!=('127.0.0.1',self.port,self.db,self.user):
            raise RuntimeError('实例配置与项目隔离要求不符')
        self.password=cfg['MYSQL_PASSWORD']
        if not self.password or not self.password.isalnum():raise RuntimeError('私有数据库密码须为字母数字组合')
    def connect(self):
        return pymysql.connect(host='127.0.0.1',port=self.port,user=self.user,password=self.password,
            database=self.db,charset='utf8mb4',connect_timeout=3)
    @contextlib.contextmanager
    def server(self):
        exe=Path(r'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe')
        args=[str(exe),'--no-defaults','--datadir='+str(self.data),'--bind-address=127.0.0.1',
            '--mysqlx=OFF','--port='+str(self.port),'--innodb-buffer-pool-size=64M']
        if not self.data.exists():subprocess.run(args+['--initialize-insecure'],check=True)
        init=self.env.with_suffix('.setup.tmp' if self.env.name=='.env' else '.test-setup.tmp')
        flag=self.data/'ready.flag'
        if not flag.exists():
            init.write_text("ALTER USER 'root'@'localhost' ACCOUNT LOCK;\n"
                f"CREATE DATABASE IF NOT EXISTS {self.db} CHARACTER SET utf8mb4;\n"
                f"CREATE USER IF NOT EXISTS '{self.user}'@'127.0.0.1' IDENTIFIED BY '{self.password}';\n"
                f"GRANT SELECT,INSERT,UPDATE,CREATE ON {self.db}.* TO '{self.user}'@'127.0.0.1';\n"
                f"GRANT SHUTDOWN ON *.* TO '{self.user}'@'127.0.0.1';\n")
            args+=['--init-file='+str(init)]
        proc=subprocess.Popen(args)
        ready=False
        try:
            for _ in range(90):
                if proc.poll() is not None:raise RuntimeError('项目数据库未启动')
                try:
                    with self.connect() as conn,conn.cursor() as c:
                        c.execute('SELECT @@datadir')
                        if Path(c.fetchone()[0]).resolve()!=self.data.resolve():raise RuntimeError('数据目录不匹配')
                        ready=True
                        c.execute("""CREATE TABLE IF NOT EXISTS news (
                            id CHAR(32) PRIMARY KEY, created TIMESTAMP(6) DEFAULT CURRENT_TIMESTAMP(6),
                            payload JSON NOT NULL, verdict VARCHAR(16) NOT NULL DEFAULT 'pending',
                            version INT NOT NULL DEFAULT 0)""")
                    break
                except pymysql.Error:time.sleep(.4)
            else:raise RuntimeError('项目数据库连接超时')
            flag.touch()
            init.unlink(missing_ok=True)
            yield self
        finally:
            init.unlink(missing_ok=True)
            if proc.poll() is None:
                if ready:
                    with self.connect() as conn,conn.cursor() as c:c.execute('SHUTDOWN')
                else:proc.terminate()
                proc.wait(timeout=50)
    def history(self):
        with self.connect() as con,con.cursor() as c:
            c.execute('SELECT id,payload,verdict,version FROM news ORDER BY created DESC LIMIT 100')
            return [dict(json.loads(p),id=i,verdict=v,version=n) for i,p,v,n in c.fetchall()]
    def get(self,key):
        with self.connect() as con,con.cursor() as c:
            c.execute('SELECT payload,verdict,version FROM news WHERE id=%s',(key,))
            row=c.fetchone()
            return dict(json.loads(row[0]),id=key,verdict=row[1],version=row[2]) if row else None
    def insert(self,key,row):
        with self.connect() as con,con.cursor() as c:
            c.execute('INSERT INTO news(id,payload) VALUES (%s,%s)',(key,json.dumps(row,ensure_ascii=False)))
            con.commit()
    def review(self,key,version,verdict):
        with self.connect() as con,con.cursor() as c:
            c.execute('SELECT payload,version FROM news WHERE id=%s FOR UPDATE',(key,))
            row=c.fetchone()
            if not row:raise KeyError
            if row[1]!=version:raise ValueError('复核结果已变更，请刷新后再试。')
            if verdict=='accepted' and json.loads(row[0])['status']=='blocked':
                raise ValueError('拦截的候选不能标记为通过。')
            c.execute('UPDATE news SET version=version+1,verdict=%s WHERE id=%s',(verdict,key))
            con.commit()
