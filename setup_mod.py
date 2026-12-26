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
version = '0.1.0'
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
  "version": "0.1.0",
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

import com.mojang.brigadier.arguments.IntegerArgumentType;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.attachment.v1.AttachmentRegistry;
import net.fabricmc.fabric.api.attachment.v1.AttachmentType;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.entity.attribute.EntityAttributeInstance;
import net.minecraft.entity.attribute.EntityAttributes;
import net.minecraft.nbt.NbtCompound;
import net.minecraft.server.command.CommandManager;
import net.minecraft.server.network.ServerPlayerEntity;
import net.minecraft.text.Text;
import net.minecraft.util.Identifier;

public class LifeSim implements ModInitializer {
    // 1 год жизни = 5 минут игры (6000 тиков)
    static final int TICKS_PER_YEAR = 6000;

    static final AttachmentType<NbtCompound> LIFE = AttachmentRegistry.<NbtCompound>builder()
            .persistent(NbtCompound.CODEC)
            .copyOnDeath()
            .buildAndRegister(Identifier.of("lifesim", "life"));

    private int timer = 0;

    @Override
    public void onInitialize() {
        PayloadTypeRegistry.playS2C().register(OpenScreenPayload.ID, OpenScreenPayload.CODEC);
        PayloadTypeRegistry.playC2S().register(ChoosePayload.ID, ChoosePayload.CODEC);

        ServerPlayConnectionEvents.JOIN.register((handler, sender, server) -> {
            if (!handler.player.hasAttached(LIFE)) {
                ServerPlayNetworking.send(handler.player, new OpenScreenPayload());
            }
        });

        ServerPlayNetworking.registerGlobalReceiver(ChoosePayload.ID, (payload, context) -> {
            ServerPlayerEntity player = context.player();
            if (player.hasAttached(LIFE)) return;
            NbtCompound data = new NbtCompound();
            data.putBoolean("girl", payload.girl());
            data.putLong("ticks", 0);
            player.setAttached(LIFE, data);
            apply(player, data);
            player.sendMessage(Text.literal(payload.girl()
                    ? "Ты родилась! Ты девочка."
                    : "Ты родился! Ты мальчик."), false);
        });

        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (++timer < 20) return;
            timer = 0;
            for (ServerPlayerEntity player : server.getPlayerManager().getPlayerList()) {
                if (!player.hasAttached(LIFE)) continue;
                NbtCompound data = player.getAttached(LIFE).copy();
                data.putLong("ticks", data.getLong("ticks") + 20);
                player.setAttached(LIFE, data);
                apply(player, data);
            }
        });

        CommandRegistrationCallback.EVENT.register((dispatcher, access, env) -> dispatcher.register(
                CommandManager.literal("life")
                        .requires(source -> source.hasPermissionLevel(2))
                        .then(CommandManager.literal("age")
                                .then(CommandManager.argument("years", IntegerArgumentType.integer(0, 100))
                                        .executes(ctx -> {
                                            ServerPlayerEntity player = ctx.getSource().getPlayerOrThrow();
                                            if (!player.hasAttached(LIFE)) return 0;
                                            NbtCompound data = player.getAttached(LIFE).copy();
                                            long years = IntegerArgumentType.getInteger(ctx, "years");
                                            data.putLong("ticks", years * TICKS_PER_YEAR);
                                            player.setAttached(LIFE, data);
                                            apply(player, data);
                                            return 1;
                                        })))
                        .then(CommandManager.literal("reset").executes(ctx -> {
                            ServerPlayerEntity player = ctx.getSource().getPlayerOrThrow();
                            player.removeAttached(LIFE);
                            ServerPlayNetworking.send(player, new OpenScreenPayload());
                            return 1;
                        }))));
    }

    private static void apply(ServerPlayerEntity player, NbtCompound data) {
        long age = data.getLong("ticks") / TICKS_PER_YEAR;
        double growth = Math.min(age, 18) / 18.0;

        EntityAttributeInstance scale = player.getAttributeInstance(EntityAttributes.GENERIC_SCALE);
        if (scale != null) scale.setBaseValue(0.35 + 0.65 * growth);

        EntityAttributeInstance speed = player.getAttributeInstance(EntityAttributes.GENERIC_MOVEMENT_SPEED);
        if (speed != null) speed.setBaseValue(0.1 * (0.5 + 0.5 * growth));

        boolean girl = data.getBoolean("girl");
        String stage;
        if (age < 3) stage = girl ? "Малышка" : "Малыш";
        else if (age < 12) stage = girl ? "Девочка" : "Мальчик";
        else if (age < 18) stage = "Подросток";
        else stage = girl ? "Женщина" : "Мужчина";

        player.sendMessage(Text.literal(stage + " | Возраст: " + age), true);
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
