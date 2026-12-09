create table if not exists admins(id bigserial primary key, nombre varchar(80), correo varchar(120) unique not null, clave_hash varchar(100) not null, totp_secret varchar(40) not null, rol varchar(20) not null, activo smallint not null default 1, intentos int not null default 0, bloqueado_hasta timestamptz, creado timestamptz not null default now());
create table if not exists usuarios_local(uid varchar(40) primary key, nombre varchar(80), correo varchar(120) unique not null, clave_hash varchar(100) not null, creado timestamptz not null default now());
create table if not exists pendientes(id bigserial primary key, uid varchar(80), coleccion varchar(20), datos text, creado timestamptz not null default now());
create table if not exists analisis(id bigserial primary key, ciudad varchar(80), tono varchar(60), creado timestamptz not null default now());
create table if not exists solicitudes(id bigserial primary key, nombre varchar(80), correo varchar(120), tipo varchar(30), mensaje text, estado varchar(20) not null default 'nueva', creado timestamptz not null default now());
create table if not exists notificaciones(id bigserial primary key, tipo varchar(30), texto varchar(255), leida smallint not null default 0, creado timestamptz not null default now());
create table if not exists ajustes(clave varchar(30) primary key, valor text);
alter table admins enable row level security; alter table usuarios_local enable row level security; alter table pendientes enable row level security;
alter table analisis enable row level security; alter table solicitudes enable row level security; alter table notificaciones enable row level security; alter table ajustes enable row level security;
