# -*- coding: utf-8 -*-
# Создаёт все файлы мода "Симулятор жизни" (Minecraft 1.21.1, Fabric)
import os

FILES = {}

FILES["settings.gradle"] = """
pluginManagement {
    repositories {
        maven { url = 'https://maven.fabricmc.net/' }
        gradlePluginPortal()
    }
}
rootProject.name = 'lifesim'
"""

FILES["build.gradle"] = """
plugins {
    id 'fabric-loom' version '1.7-SNAPSHOT'
}
version = '0.2.0'
group = 'com.lifesim'

dependencies {
    minecraft 'com.mojang:minecraft:1.21.1'
    mappings 'net.fabricmc:yarn:1.21.1+build.3:v2'
    modImplementation 'net.fabricmc:fabric-loader:0.16.10'
    modImplementation 'net.fabricmc.fabric-api:fabric-api:0.115.0+1.21.1'
}
java {
    sourceCompatibility = JavaVersion.VERSION_21
    targetCompatibility = JavaVersion.VERSION_21
}
tasks.withType(JavaCompile).configureEach {
    options.encoding = 'UTF-8'
    options.release = 21
}
"""

FILES["gradle.properties"] = """
org.gradle.jvmargs=-Xmx2G
"""

FILES["src/main/resources/fabric.mod.json"] = """
{
  "schemaVersion": 1,
  "id": "lifesim",
  "version": "0.2.0",
  "name": "Симулятор жизни",
  "environment": "*",
  "entrypoints": {
    "main": ["com.lifesim.LifeSim"],
    "client": ["com.lifesim.LifeSimClient"]
  },
  "depends": {
    "fabricloader": ">=0.16.0",
    "minecraft": "1.21.1",
    "java": ">=21",
    "fabric-api": "*"
  }
}
"""

J = "src/main/java/com/lifesim/"

FILES[J + "OpenScreenPayload.java"] = """
package com.lifesim;

import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.packet.CustomPayload;
import net.minecraft.util.Identifier;

public record OpenScreenPayload() implements CustomPayload {
    public static final CustomPayload.Id<OpenScreenPayload> ID =
            new CustomPayload.Id<>(Identifier.of("lifesim", "open_screen"));
    public static final PacketCodec<RegistryByteBuf, OpenScreenPayload> CODEC =
            PacketCodec.unit(new OpenScreenPayload());

    @Override
    public CustomPayload.Id<? extends CustomPayload> getId() {
        return ID;
    }
}
"""

FILES[J + "ChoosePayload.java"] = """
package com.lifesim;

import net.minecraft.network.RegistryByteBuf;
import net.minecraft.network.codec.PacketCodec;
import net.minecraft.network.codec.PacketCodecs;
import net.minecraft.network.packet.CustomPayload;
import net.minecraft.util.Identifier;

public record ChoosePayload(boolean girl) implements CustomPayload {
    public static final CustomPayload.Id<ChoosePayload> ID =
            new CustomPayload.Id<>(Identifier.of("lifesim", "choose"));
    public static final PacketCodec<RegistryByteBuf, ChoosePayload> CODEC =
            PacketCodec.tuple(PacketCodecs.BOOL, ChoosePayload::girl, ChoosePayload::new);

    @Override
    public CustomPayload.Id<? extends CustomPayload> getId() {
        return ID;
    }
}
"""

FILES[J + "LifeSim.java"] = """
package com.lifesim;

import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.attachment.v1.AttachmentRegistry;
import net.fabricmc.fabric.api.attachment.v1.AttachmentType;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.message.v1.ServerMessageEvents;
import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.entity.attribute.EntityAttributeInstance;
import net.minecraft.entity.attribute.EntityAttributes;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.server.command.CommandManager;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.stat.Stats;
import net.minecraft.text.Text;
import net.minecraft.util.Identifier;
import net.minecraft.util.math.BlockPos;
import java.util.Random;

public class LifeSim implements ModInitializer {
    static final AttachmentType<NbtCompound> LIFE = AttachmentRegistry.<NbtCompound>builder()
            .persistent(NbtCompound.CODEC)
            .copyOnDeath()
            .buildAndRegister(Identifier.of("lifesim", "life"));

    // Шанс родиться в семье (в процентах). Остальное - детдом
    static final int FAMILY_CHANCE = 70;

    static final String[] BOYS = {"Майк", "Алекс", "Джек", "Макс", "Лео", "Дэн"};
    static final String[] GIRLS = {"Эмма", "Лили", "Софи", "Мия", "Кейт", "Анна"};

    // Возраст ДО выполнения задания с этим номером
    static final int[] AGES = {0, 1, 3, 6, 8, 10, 11, 13, 15, 18};
    static final String[] TASKS = {
            "Сделай первые шаги: пройди 20 блоков",
            "Научись говорить: напиши в чат слово мама",
            "Научись прыгать: прыгни 10 раз",
            "Научись читать: напиши в чат слово кот",
            "Научись писать: напиши в чат своё имя",
            "Тебе 10 лет: дойди до школы (жёлтое здание)",
            "Урок математики: сколько будет 6 * 7? Напиши в чат",
            "Урок географии: в какой стране Калифорния? Напиши в чат",
            "Физкультура: пробеги 200 блоков"
    };

    private final Random random = new Random();
    private int timer = 0;

    @Override
    public void onInitialize() {
        PayloadTypeRegistry.playS2C().register(OpenScreenPayload.ID, OpenScreenPayload.CODEC);
        PayloadTypeRegistry.playC2S().register(ChoosePayload.ID, ChoosePayload.CODEC);

        ServerPlayConnectionEvents.JOIN.register((handler, sender, server) -> {
            NbtCompound data = handler.player.getAttached(LIFE);
            if (data == null || !data.contains("name")) {
                ServerPlayNetworking.send(handler.player, new OpenScreenPayload());
            }
        });

        ServerPlayNetworking.registerGlobalReceiver(ChoosePayload.ID,
                (payload, context) -> born(context.player(), payload.girl()));

        ServerMessageEvents.CHAT_MESSAGE.register((message, player, params) -> {
            NbtCompound data = player.getAttached(LIFE);
            if (data == null || !data.contains("name")) return;
            String text = message.getContent().getString().trim().toLowerCase();
            String answer = switch (data.getInt("task")) {
                case 1 -> "мама";
                case 3 -> "кот";
                case 4 -> data.getString("name").toLowerCase();
                case 6 -> "42";
                case 7 -> "сша";
                default -> null;
            };
            if (answer != null && answer.equals(text)) complete(player, data.copy());
        });

        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (++timer < 10) return;
            timer = 0;
            for (ServerPlayerEntity player : server.getPlayerManager().getPlayerList()) {
                NbtCompound old = player.getAttached(LIFE);
                if (old != null && old.contains("name")) update(player, old.copy());
            }
        });

        CommandRegistrationCallback.EVENT.register((dispatcher, access, env) -> dispatcher.register(
                CommandManager.literal("life")
                        .then(CommandManager.literal("task").executes(ctx -> {
                            ServerPlayerEntity player = ctx.getSource().getPlayerOrThrow();
                            NbtCompound data = player.getAttached(LIFE);
                            if (data != null) tellTask(player, data);
                            return 1;
                        }))
                        .then(CommandManager.literal("skip")
                                .requires(source -> source.hasPermissionLevel(2))
                                .executes(ctx -> {
                                    ServerPlayerEntity player = ctx.getSource().getPlayerOrThrow();
                                    NbtCompound data = player.getAttached(LIFE);
                                    if (data != null && data.getInt("task") < TASKS.length) {
                                        complete(player, data.copy());
                                    }
                                    return 1;
                                }))));
    }

    private void born(ServerPlayerEntity player, boolean girl) {
        NbtCompound old = player.getAttached(LIFE);
        if (old != null && old.contains("name")) return;

        String[] names = girl ? GIRLS : BOYS;
        boolean family = random.nextInt(100) < FAMILY_CHANCE;

        NbtCompound data = new NbtCompound();
        data.putBoolean("girl", girl);
        data.putBoolean("family", family);
        data.putString("name", names[random.nextInt(names.length)]);
        data.putInt("task", 0);

        ServerWorld world = player.getServer().getOverworld();
        BlockPos center = Town.build(world, player.getBlockX(), player.getBlockZ(), family);
        data.putInt("x", center.getX());
        data.putInt("y", center.getY());
        data.putInt("z", center.getZ());

        BlockPos start = Town.startPos(center, family);
        player.teleport(world, start.getX() + 0.5, start.getY(), start.getZ() + 0.5, 0f, 0f);
        startTask(player, data);
        player.setAttached(LIFE, data);
        apply(player, data);

        String child = girl ? "Ты родилась" : "Ты родился";
        player.sendMessage(Text.literal(child + " в Калифорнии, США!"), false);
        player.sendMessage(Text.literal(family
                ? "У тебя есть мама и папа. Они назвали тебя: " + data.getString("name")
                : "Ты в детдоме. Воспитательница дала тебе имя: " + data.getString("name")), false);
        tellTask(player, data);
    }

    private static int jumps(ServerPlayerEntity player) {
        return player.getStatHandler().getStat(Stats.CUSTOM.getOrCreateStat(Stats.JUMP));
    }

    private static void startTask(ServerPlayerEntity player, NbtCompound data) {
        data.putDouble("walked", 0);
        data.putDouble("lastX", player.getX());
        data.putDouble("lastZ", player.getZ());
        data.putInt("jumpStart", jumps(player));
    }

    private static void tellTask(ServerPlayerEntity player, NbtCompound data) {
        int task = data.getInt("task");
        player.sendMessage(Text.literal(task < TASKS.length
                ? "Задание: " + TASKS[task]
                : "Ты взрослый человек! Новые задания скоро."), false);
    }

    private static void complete(ServerPlayerEntity player, NbtCompound data) {
        int task = data.getInt("task") + 1;
        data.putInt("task", task);
        startTask(player, data);
        player.setAttached(LIFE, data);
        apply(player, data);
        player.sendMessage(Text.literal("Молодец! Тебе теперь " + AGES[task] + " лет."), false);
        tellTask(player, data);
    }

    private static void update(ServerPlayerEntity player, NbtCompound data) {
        int task = data.getInt("task");

        double dx = player.getX() - data.getDouble("lastX");
        double dz = player.getZ() - data.getDouble("lastZ");
        double step = Math.sqrt(dx * dx + dz * dz);
        if (step < 15) data.putDouble("walked", data.getDouble("walked") + step);
        data.putDouble("lastX", player.getX());
        data.putDouble("lastZ", player.getZ());

        String progress = "";
        boolean done = false;
        if (task == 0 || task == 8) {
            int goal = task == 0 ? 20 : 200;
            int now = (int) data.getDouble("walked");
            progress = " | " + now + "/" + goal;
            done = now >= goal;
        } else if (task == 2) {
            int now = jumps(player) - data.getInt("jumpStart");
            progress = " | " + now + "/10";
            done = now >= 10;
        } else if (task == 5) {
            BlockPos school = Town.schoolPos(new BlockPos(data.getInt("x"), data.getInt("y"), data.getInt("z")));
            done = player.getBlockPos().isWithinDistance(school, 5);
        }

        if (done) {
            complete(player, data);
            return;
        }
        player.setAttached(LIFE, data);
        apply(player, data);
        player.sendMessage(Text.literal(data.getString("name") + " | " + AGES[task] + " лет" + progress), true);
    }

    private static void apply(ServerPlayerEntity player, NbtCompound data) {
        double growth = AGES[data.getInt("task")] / 18.0;

        EntityAttributeInstance scale = player.getAttributeInstance(EntityAttributes.GENERIC_SCALE);
        if (scale != null) scale.setBaseValue(0.4 + 0.6 * growth);

        EntityAttributeInstance speed = player.getAttributeInstance(EntityAttributes.GENERIC_MOVEMENT_SPEED);
        if (speed != null) speed.setBaseValue(0.1 * (0.6 + 0.4 * growth));
    }
}
"""

FILES[J + "Town.java"] = """
package com.lifesim;

import net.minecraft.block.Block;
import net.minecraft.block.BlockState;
import net.minecraft.block.Blocks;
import net.minecraft.entity.EntityType;
import net.minecraft.entity.passive.VillagerEntity;
import net.minecraft.server.world.ServerWorld;
import net.minecraft.state.property.Properties;
import net.minecraft.text.Text;
import net.minecraft.util.math.BlockPos;
import net.minecraft.world.Heightmap;

public class Town {
    static final int R = 36;

    static BlockPos startPos(BlockPos c, boolean family) {
        return family ? c.add(-16, 1, -14) : c.add(15, 1, -14);
    }

    static BlockPos schoolPos(BlockPos c) {
        return c.add(-17, 1, 16);
    }

    static BlockPos build(ServerWorld w, int cx, int cz, boolean family) {
        int top = w.getTopY(Heightmap.Type.MOTION_BLOCKING_NO_LEAVES, cx, cz) - 1;
        BlockPos c = new BlockPos(cx, Math.max(top, w.getSeaLevel()), cz);

        // Ровная площадка и дороги
        for (int x = -R; x <= R; x++) {
            for (int z = -R; z <= R; z++) {
                boolean road = Math.abs(x) <= 2 || Math.abs(z) <= 2;
                set(w, c.add(x, -1, z), Blocks.DIRT);
                set(w, c.add(x, 0, z), road ? Blocks.GRAY_CONCRETE : Blocks.GRASS_BLOCK);
                for (int y = 1; y <= 20; y++) set(w, c.add(x, y, z), Blocks.AIR);
                if ((x == 0 && Math.abs(z) > 2 && z % 3 != 0) || (z == 0 && Math.abs(x) > 2 && x % 3 != 0)) {
                    set(w, c.add(x, 0, z), Blocks.YELLOW_CONCRETE);
                }
            }
        }

        // Дом семьи, детдом, школа (входы смотрят на дорогу)
        house(w, c.add(-20, 0, -18), 9, 8, Blocks.WHITE_TERRACOTTA, true);
        house(w, c.add(8, 0, -18), 15, 10, Blocks.BRICKS, true);
        house(w, c.add(-24, 0, 10), 15, 12, Blocks.YELLOW_CONCRETE, false);

        // Соседние дома
        house(w, c.add(8, 0, 10), 8, 8, Blocks.ORANGE_TERRACOTTA, false);
        house(w, c.add(22, 0, 10), 8, 8, Blocks.SMOOTH_SANDSTONE, false);
        house(w, c.add(-33, 0, -18), 8, 8, Blocks.SMOOTH_SANDSTONE, true);
        house(w, c.add(26, 0, -18), 8, 8, Blocks.WHITE_TERRACOTTA, true);

        // Пальмы вдоль дороги
        for (int i = -32; i <= 32; i += 8) {
            if (Math.abs(i) < 6) continue;
            palm(w, c.add(i, 1, 5));
            palm(w, c.add(i, 1, -5));
        }

        if (family) {
            person(w, c.add(-18, 1, -13), "Мама");
            person(w, c.add(-14, 1, -13), "Папа");
        } else {
            person(w, c.add(13, 1, -13), "Воспитательница");
        }
        person(w, c.add(-19, 1, 19), "Учитель");
        return c;
    }

    // doorSouth: true - дверь на южной стене, false - на северной
    private static void house(ServerWorld w, BlockPos p, int width, int depth, Block wall, boolean doorSouth) {
        for (int x = 0; x < width; x++) {
            for (int z = 0; z < depth; z++) {
                boolean edge = x == 0 || z == 0 || x == width - 1 || z == depth - 1;
                set(w, p.add(x, 0, z), Blocks.OAK_PLANKS);
                set(w, p.add(x, 5, z), Blocks.DARK_OAK_PLANKS);
                if (!edge) continue;
                for (int y = 1; y <= 4; y++) {
                    boolean window = y == 2 && (x + z) % 3 == 0;
                    set(w, p.add(x, y, z), window ? Blocks.GLASS : wall);
                }
            }
        }
        int doorZ = doorSouth ? depth - 1 : 0;
        for (int y = 1; y <= 2; y++) {
            set(w, p.add(width / 2, y, doorZ), Blocks.AIR);
        }
        set(w, p.add(width / 2, 5, depth / 2), Blocks.SEA_LANTERN);
    }

    private static void palm(ServerWorld w, BlockPos p) {
        for (int y = 0; y < 6; y++) set(w, p.add(0, y, 0), Blocks.JUNGLE_LOG);
        BlockState leaves = Blocks.JUNGLE_LEAVES.getDefaultState().with(Properties.PERSISTENT, true);
        BlockPos top = p.add(0, 6, 0);
        w.setBlockState(top, leaves, Block.NOTIFY_LISTENERS);
        for (int i = 1; i <= 2; i++) {
            w.setBlockState(top.add(i, 1 - i, 0), leaves, Block.NOTIFY_LISTENERS);
            w.setBlockState(top.add(-i, 1 - i, 0), leaves, Block.NOTIFY_LISTENERS);
            w.setBlockState(top.add(0, 1 - i, i), leaves, Block.NOTIFY_LISTENERS);
            w.setBlockState(top.add(0, 1 - i, -i), leaves, Block.NOTIFY_LISTENERS);
        }
    }

    private static void person(ServerWorld w, BlockPos p, String name) {
        VillagerEntity v = EntityType.VILLAGER.create(w);
        if (v == null) return;
        v.refreshPositionAndAngles(p.getX() + 0.5, p.getY(), p.getZ() + 0.5, 0f, 0f);
        v.setCustomName(Text.literal(name));
        v.setCustomNameVisible(true);
        v.setAiDisabled(true);
        v.setInvulnerable(true);
        v.setPersistent();
        w.spawnEntity(v);
    }

    private static void set(ServerWorld w, BlockPos p, Block block) {
        w.setBlockState(p, block.getDefaultState(), Block.NOTIFY_LISTENERS | Block.FORCE_STATE);
    }
}
"""

FILES[J + "GenderScreen.java"] = """
package com.lifesim;

import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.minecraft.client.gui.DrawContext;
import net.minecraft.client.gui.screen.Screen;
import net.minecraft.client.gui.widget.ButtonWidget;
import net.minecraft.text.Text;

public class GenderScreen extends Screen {
    public GenderScreen() {
        super(Text.literal("Кем ты хочешь быть?"));
    }

    @Override
    protected void init() {
        int x = width / 2 - 75;
        int y = height / 2 - 20;
        addDrawableChild(ButtonWidget.builder(Text.literal("Мальчик"), b -> choose(false))
                .dimensions(x, y, 150, 20).build());
        addDrawableChild(ButtonWidget.builder(Text.literal("Девочка"), b -> choose(true))
                .dimensions(x, y + 26, 150, 20).build());
    }

    private void choose(boolean girl) {
        ClientPlayNetworking.send(new ChoosePayload(girl));
        close();
    }

    @Override
    public void render(DrawContext context, int mouseX, int mouseY, float delta) {
        super.render(context, mouseX, mouseY, delta);
        context.drawCenteredTextWithShadow(textRenderer, title, width / 2, height / 2 - 45, 0xFFFFFF);
    }

    @Override
    public boolean shouldCloseOnEsc() {
        return false;
    }

    @Override
    public boolean shouldPause() {
        return false;
    }
}
"""

FILES[J + "LifeSimClient.java"] = """
package com.lifesim;

import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayConnectionEvents;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;

public class LifeSimClient implements ClientModInitializer {
    private boolean needScreen = false;

    @Override
    public void onInitializeClient() {
        ClientPlayNetworking.registerGlobalReceiver(OpenScreenPayload.ID,
                (payload, context) -> needScreen = true);

        ClientPlayConnectionEvents.DISCONNECT.register((handler, client) -> needScreen = false);

        // Ждём, пока мир загрузится, и только потом открываем экран
        ClientTickEvents.END_CLIENT_TICK.register(client -> {
            if (needScreen && client.player != null && client.currentScreen == null) {
                needScreen = false;
                client.setScreen(new GenderScreen());
            }
        });
    }
}
"""

for path, text in FILES.items():
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.lstrip())
    print("Создан:", path)
